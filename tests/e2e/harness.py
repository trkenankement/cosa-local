"""One isolated Home Assistant with this integration and a synthetic Cosa.

    with start_instance() as ha:
        browser = ha.open_browser()

Every instance has its own temporary config directory, HTTP port, LAN address
and thermostat, so several can run at the same time. Only processes started
here are stopped, by their own handle.
"""

from __future__ import annotations

from contextlib import suppress
import ctypes
from datetime import datetime, timezone
from functools import cache
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
from typing import TYPE_CHECKING, Any
import urllib.error
import urllib.parse
import urllib.request

from .device import Identity, SyntheticDevice, Thermostat
from .history import seed_history

if TYPE_CHECKING:
    from .browser import Browser

REPOSITORY = Path(__file__).resolve().parents[2]
INTEGRATION = REPOSITORY / 'custom_components' / 'cosa_local'
CONFIGURATION = Path(__file__).with_name('configuration.yaml')
DEFAULT_CHROMIUM = Path('/opt/pw-browsers/chromium')

# The integration listens only on a private LAN address, always on port 8883.
# Slot N uses 10.77.0.N for Home Assistant and 10.77.0.(N+100) for the device.
NETWORK = '10.77.0.'
SLOTS = range(11, 100)
DEVICE_OFFSET = 100
FIRST_HTTP_PORT = 18100

OUTDOOR_SENSOR = 'sensor.outdoor_temperature'
PANEL_TABS = ('general', 'program', 'statistics', 'device')


# ---- prerequisites --------------------------------------------------------


def hass_python() -> str:
    """Python with Home Assistant; it may be another one than the test's own."""
    return os.environ.get('COSA_E2E_HASS_PYTHON') or sys.executable


def chromium_path() -> str | None:
    """Chromium to use; ``None`` means the one installed by Playwright."""
    configured = os.environ.get('COSA_TEST_CHROMIUM')
    if configured:
        return configured
    return str(DEFAULT_CHROMIUM) if DEFAULT_CHROMIUM.exists() else None


@cache
def missing_prerequisite() -> str | None:
    """Why the tests cannot run here, or ``None`` when everything is present."""
    if sys.platform != 'linux':
        return 'Linux is needed'
    if importlib.util.find_spec('playwright') is None:
        return 'playwright is not installed'
    check = (
        "import importlib.util as u, sys; sys.exit(not (u.find_spec('homeassistant') and u.find_spec('hass_frontend')))"
    )
    try:
        found = subprocess.run([hass_python(), '-c', check], timeout=30, check=False).returncode == 0
    except OSError:
        found = False
    if not found:
        return 'Home Assistant and its frontend are not installed (COSA_E2E_HASS_PYTHON)'
    try:
        ensure_lan_address(NETWORK + str(SLOTS[0]))
    except OSError as error:
        return f'no local address in {NETWORK}0/24, see tests/e2e/README.md ({error})'
    return None


# ---- LAN addresses --------------------------------------------------------


def can_bind(address: str, port: int = 0) -> bool:
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((address, port))
        except OSError:
            return False
    return True


def ensure_lan_address(address: str) -> None:
    """Make 10.77.0.0/24 local to this machine; needs root the first time.

    One address with a /24 mask on the loopback interface makes the whole
    network local, so this runs at most once per boot or container.
    """
    if can_bind(address):
        return
    add_loopback_network(NETWORK + '1', 24)
    if not can_bind(address):
        raise OSError(f'{address} is not usable')


def add_loopback_network(address: str, prefix: int) -> None:
    """``ip address add <address>/<prefix> dev lo`` without the ip tool."""
    new_address, request, acknowledge, create = 20, 0x1, 0x4, 0x400
    attributes = b''.join(struct.pack('=HH4s', 8, kind, socket.inet_aton(address)) for kind in (1, 2))
    body = struct.pack('=BBBBI', socket.AF_INET, prefix, 0, 0, socket.if_nametoindex('lo')) + attributes
    header = struct.pack('=IHHII', 16 + len(body), new_address, request | acknowledge | create, 1, 0)
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, socket.NETLINK_ROUTE) as netlink:
        netlink.send(header + body)
        error = struct.unpack_from('=i', netlink.recv(4096), 16)[0]
    if error:
        raise OSError(-error, os.strerror(-error))


class Slot:
    """A number that no other running instance on this machine uses."""

    def __init__(self) -> None:
        self._lock = socket.socket(socket.AF_UNIX)
        self.number = self._claim()
        self.host = NETWORK + str(self.number)
        self.device_ip = NETWORK + str(self.number + DEVICE_OFFSET)
        self.http_port = FIRST_HTTP_PORT + self.number

    def _claim(self) -> int:
        for number in SLOTS:
            if not (can_bind(NETWORK + str(number), 8883) and can_bind('127.0.0.1', FIRST_HTTP_PORT + number)):
                continue
            with suppress(OSError):
                # An abstract socket name: the kernel frees it with this process.
                self._lock.bind(f'\0cosa-local-e2e-{number}')
                return number
        self._lock.close()
        raise RuntimeError('no free test address')

    def release(self) -> None:
        self._lock.close()


# ---- Home Assistant -------------------------------------------------------


class ApiError(RuntimeError):
    """An HTTP error answer of Home Assistant."""


def stop_with_parent() -> None:
    """In the child: receive SIGTERM when the test process dies, even if killed."""
    pr_set_pdeathsig = 1
    ctypes.CDLL(None).prctl(pr_set_pdeathsig, signal.SIGTERM)


class Instance:
    """Use start_instance(); see the module docstring."""

    def __init__(self, *, language: str = 'tr', keep_files: bool = False) -> None:
        self.language, self.keep_files = language, keep_files
        self.slot = Slot()
        self.host, self.device_ip = self.slot.host, self.slot.device_ip
        self.url = f'http://127.0.0.1:{self.slot.http_port}'
        self.config_dir = Path(tempfile.mkdtemp(prefix='cosa-e2e-'))
        self.device: SyntheticDevice | None = None
        self.entry_id: str | None = None
        self.simulation_entry_id: str | None = None
        self._process: subprocess.Popen | None = None
        self._tokens: dict[str, Any] = {}
        self._browsers: list[Browser] = []
        # Requests go to this machine only, never through a configured proxy.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def __enter__(self) -> Instance:
        return self

    def __exit__(self, *_exception) -> None:
        self.stop()

    # ---- process ----------------------------------------------------------

    def write_configuration(self) -> None:
        text = CONFIGURATION.read_text('utf-8').replace('LANGUAGE', self.language)
        (self.config_dir / 'configuration.yaml').write_text(text, 'utf-8')
        # A copy: edits in the repository do not change a running instance.
        shutil.copytree(
            INTEGRATION,
            self.config_dir / 'custom_components' / INTEGRATION.name,
            ignore=shutil.ignore_patterns('__pycache__'),
        )
        storage = self.config_dir / '.storage'
        storage.mkdir()
        for stored in (http_storage(self.slot.http_port), onboarding_storage()):
            (storage / stored['key']).write_text(json.dumps(stored), 'utf-8')

    def start_home_assistant(self, timeout: float = 300) -> None:
        """Start and wait until everything is loaded, creating the user if needed.

        The very first start of a new environment also installs the packages of
        Home Assistant's own integrations, hence the long timeout.
        """
        with self.log_path.open('ab') as log:
            self._process = subprocess.Popen(
                [hass_python(), '-m', 'homeassistant', '--config', str(self.config_dir)],
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                preexec_fn=stop_with_parent,
                # Not the caller's folder: Python would load the integration from there, not our copy.
                cwd=self.config_dir,
            )
        self.wait_until(self._answers, timeout, 'Home Assistant did not start')
        if not self._tokens:
            self.onboard()
        # It answers long before that, but pages opened too early stay empty.
        self.wait_until(self._running, timeout, 'Home Assistant did not finish starting')

    def _answers(self) -> bool:
        if self._process.poll() is not None:
            raise RuntimeError(f'Home Assistant ended with {self._process.returncode}:\n{self.log_text()[-3000:]}')
        with suppress(OSError):
            self._request('GET', '/manifest.json')
            return True
        return False

    def _running(self) -> bool:
        return self._answers() and self.api('GET', '/api/config')['state'] == 'RUNNING'

    def stop_home_assistant(self) -> None:
        if self._process is None:
            return
        self._process.terminate()
        try:
            self._process.wait(30)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._process = None

    def restart_home_assistant(self) -> None:
        """Stop and start; the device reconnects by itself, an open page too."""
        self.stop_home_assistant()
        self.start_home_assistant()

    def stop(self) -> None:
        """End everything this instance started and delete its files."""
        for browser in self._browsers:
            with suppress(Exception):  # an already closed browser must not stop the cleanup
                browser.close()
        self._browsers.clear()
        if self.device is not None:
            self.device.stop()
        self.stop_home_assistant()
        self.slot.release()
        if not self.keep_files:
            shutil.rmtree(self.config_dir, ignore_errors=True)

    @property
    def log_path(self) -> Path:
        return self.config_dir / 'hass.out'

    def log_text(self) -> str:
        return self.log_path.read_text('utf-8', errors='replace')

    # ---- HTTP API ---------------------------------------------------------

    def _request(
        self, method: str, path: str, body: Any = None, *, token: str | None = None, form: bool = False
    ) -> Any:
        headers, data = {}, None
        if body is not None:
            data = (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
            headers['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
        if token:
            headers['Authorization'] = 'Bearer ' + token
        request = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        try:
            with self._opener.open(request, timeout=20) as response:
                text = response.read().decode()
        except urllib.error.HTTPError as error:
            raise ApiError(f'{method} {path}: {error.code} {error.read().decode()[:500]}') from None
        return json.loads(text) if text else None

    def api(self, method: str, path: str, body: Any = None) -> Any:
        """Call Home Assistant's REST API as the test administrator."""
        return self._request(method, path, body, token=self.tokens()['access_token'])

    def tokens(self) -> dict[str, Any]:
        """Login of the test user in the form the frontend stores; renewed in time."""
        if self._tokens['expires'] < (time.time() + 300) * 1000:
            self._store_tokens({'grant_type': 'refresh_token', 'refresh_token': self._tokens['refresh_token']})
        return self._tokens

    def _store_tokens(self, grant: dict[str, str]) -> None:
        client = self.url + '/'
        answer = self._request('POST', '/auth/token', {'client_id': client, **grant}, form=True)
        self._tokens = {
            **self._tokens,
            **answer,
            'hassUrl': self.url,
            'clientId': client,
            'expires': int((time.time() + answer['expires_in']) * 1000),
        }

    def onboard(self) -> None:
        """Create the only user, with a random password that is kept nowhere."""
        user = self._request(
            'POST',
            '/api/onboarding/users',
            {
                'client_id': self.url + '/',
                'name': 'Test',
                'username': 'test',
                'password': secrets.token_hex(16),
                'language': self.language,
            },
        )
        self._store_tokens({'grant_type': 'authorization_code', 'code': user['auth_code']})

    def state(self, entity_id: str) -> dict[str, Any]:
        return self.api('GET', '/api/states/' + entity_id)

    def states(self) -> dict[str, dict[str, Any]]:
        return {state['entity_id']: state for state in self.api('GET', '/api/states')}

    def call_service(self, domain: str, service: str, **data: Any) -> Any:
        return self.api('POST', f'/api/services/{domain}/{service}', data)

    def set_outdoor_temperature(self, value: float) -> None:
        self.call_service('input_number', 'set_value', entity_id='input_number.outdoor', value=value)

    # ---- integration entries ----------------------------------------------

    def config_flow(self, *steps: dict[str, Any]) -> dict[str, Any]:
        """Walk through "Add integration"; return the last answer."""
        return self._flow('/api/config/config_entries/flow', {'handler': 'cosa_local'}, steps)

    def options_flow(self, *steps: dict[str, Any]) -> dict[str, Any]:
        """Walk through "Configure" of the thermostat entry; return the last answer."""
        return self._flow('/api/config/config_entries/options/flow', {'handler': self.entry_id}, steps)

    def _flow(self, path: str, start: dict[str, Any], steps) -> dict[str, Any]:
        answer = self.api('POST', path, start)
        for step in steps:
            answer = self.api('POST', f'{path}/{answer["flow_id"]}', step)
        return answer

    def add_simulation(self) -> str:
        answer = self.config_flow({'next_step_id': 'simulation'})
        self.simulation_entry_id = created_entry(answer)
        return self.simulation_entry_id

    def add_device_entry(self) -> str:
        """Set up a new Cosa through the integration's own dialog."""
        answer = self.config_flow(
            {'next_step_id': 'fresh'},
            {'host': self.host, 'device_ip': self.device_ip, 'outdoor_entity': OUTDOOR_SENSOR},
        )
        self.entry_id = created_entry(answer)
        return self.entry_id

    def create_device(self, thermostat: Thermostat | None = None) -> SyntheticDevice:
        """The synthetic device for the entry, not connected yet."""
        profiles = list((self.config_dir / '.storage' / 'cosa_local').glob('*/device.json'))
        if len(profiles) != 1:
            raise RuntimeError(f'expected one device entry, found {len(profiles)}')
        identity = json.loads(profiles[0].read_text('utf-8'))['template']['identity']
        self.device = SyntheticDevice(self.host, self.device_ip, Identity(**identity), thermostat)
        return self.device

    def climate_entity(self) -> str:
        """Entity id of the real device's thermostat."""
        return next(entity for entity in self.states() if entity.startswith('climate.') and 'sim' not in entity)

    def wait_device_ready(self, timeout: float = 30) -> None:
        """Until the device is connected and Home Assistant shows its state."""
        self.device.wait_connected(timeout)

        def available() -> bool:
            return self.state(self.climate_entity())['state'] not in ('unavailable', 'unknown')

        self.wait_until(available, timeout, 'the thermostat stayed unavailable')

    # ---- browser and helpers ----------------------------------------------

    def open_browser(self, **options: Any) -> Browser:
        """Log in and open the Cosa panel; options as in browser.Browser."""
        from .browser import Browser  # needs playwright, which HA-only use does not

        browser = Browser(self, **options)
        self._browsers.append(browser)
        return browser

    @staticmethod
    def wait_until(condition, timeout: float = 10, message: str = 'condition not met') -> None:
        deadline = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > deadline:
                raise TimeoutError(message)
            time.sleep(0.2)


def created_entry(answer: dict[str, Any]) -> str:
    if answer.get('type') != 'create_entry':
        raise RuntimeError(
            f'setup dialog stopped: step {answer.get("step_id")}, '
            f'errors {answer.get("errors")}, reason {answer.get("reason")}'
        )
    return answer['result']['entry_id']


def http_storage(port: int) -> dict[str, Any]:
    """Home Assistant's stored HTTP settings, already confirmed.

    The same settings in configuration.yaml would be imported as a trial, and
    Home Assistant would ask in every page to confirm them.
    """
    stable = {
        'server_port': port,
        'server_host': ['127.0.0.1'],
        'cors_allowed_origins': [],
        'login_attempts_threshold': -1,
        'ip_ban_enabled': False,
        'ssl_profile': 'intermediate_v6',
        'use_x_frame_options': True,
        'ssl_peer_certificate_remote': False,
        'created_at': datetime.now(timezone.utc).isoformat(),
        'error': None,
        'error_message': None,
    }
    return {
        'version': 3,
        'minor_version': 2,
        'key': 'http',
        'data': {'stable': stable, 'pending': None, 'yaml_migration_done': True},
    }


def onboarding_storage() -> dict[str, Any]:
    """Only the user is still to be created.

    Finishing the other steps through the API would add cloud integrations
    (weather, radio, speech), which a test must not contact.
    """
    return {
        'version': 4,
        'minor_version': 1,
        'key': 'onboarding',
        'data': {'done': ['core_config', 'analytics', 'integration']},
    }


def start_instance(
    *,
    language: str = 'tr',
    simulation: bool = False,
    history: bool = False,
    device: bool = True,
    thermostat: Thermostat | None = None,
    keep_files: bool = False,
) -> Instance:
    """Start Home Assistant, set up the integration and connect the device.

    * ``language``: ``tr`` or ``en``, for Home Assistant and the browser.
    * ``simulation``: also add the integration's own simulation entry.
    * ``history``: 75 days of synthetic statistics.
    * ``device``: ``False`` leaves the setup of the real entry to the test.
    * ``thermostat``: initial device state, e.g. ``Thermostat(mode='station')``.
    * ``keep_files``: keep the config directory (and ``hass.out``) after stop().
    """
    if history and not device:
        raise ValueError('history belongs to the device entry')
    if reason := missing_prerequisite():
        raise RuntimeError(reason)
    instance = Instance(language=language, keep_files=keep_files)
    try:
        instance.write_configuration()
        instance.start_home_assistant()
        if simulation:
            instance.add_simulation()
        if device:
            instance.add_device_entry()
            if history:
                instance.stop_home_assistant()  # it reads the file only at startup
                seed_history(instance.config_dir, instance.entry_id)
                instance.start_home_assistant()
            instance.create_device(thermostat).start()
            instance.wait_device_ready()
    except BaseException:
        instance.stop()
        raise
    return instance
