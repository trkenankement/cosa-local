"""Startup template import and per-connection startup messages.

The device expects, on every MQTT connection, what the vendor server sends:
``config`` after it subscribes to its control topic, ``configRelaySchedule``
shortly after, ``subscription`` on the subscription topic, and ``nodeSetup``
in reply to the thermostat's node request. Historical local tests showed the
weekly ``configSchedule`` can be withheld: the device keeps and reports its own
program. Here the ``config`` is rebuilt for each connection from the imported
template overlaid with the device's own last reported state, so a reconnect
re-states the device's current settings instead of an old snapshot.
"""

from __future__ import annotations

import time as _time

from copy import deepcopy
import json
import re
import secrets
from typing import Any, Collection, Mapping

from . import mqtt_wire as w
from .credential_keys import has_credential_key
from . import protocol as p

BOOTSTRAP_FORMAT = 'cosa-local-v11-bootstrap-v1'
MAX_TEMPLATE = 64 * 1024
STATE_ROOM = 4096  # bytes kept free for the replayed device state
_ID = re.compile(r'[0-9a-f]{24}')
_MAC = re.compile(r'[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}')
_VERSION = re.compile(r'[0-9A-Za-z][0-9A-Za-z._+-]{0,31}')


class TemplateError(ValueError):
    """Generic, never includes private content."""


def _encode(obj: Any) -> bytes:
    return json.dumps(obj, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def _no_secrets(value: Any) -> None:
    if has_credential_key(value):
        raise TemplateError('credential-like field in startup template')


def _payload(messages: Mapping[str, Any], name: str) -> tuple[str, dict]:
    msg = messages.get(name)
    if not isinstance(msg, dict) or not isinstance(msg.get('topic'), str) or not isinstance(msg.get('payload'), dict):
        raise TemplateError('startup message missing')
    if msg['payload'].get('action') != name:
        raise TemplateError('startup message action mismatch')
    return msg['topic'], msg['payload']


def _optional_payload(messages: Mapping[str, Any], name: str) -> tuple[str, dict] | None:
    return None if messages.get(name) is None else _payload(messages, name)


def import_bootstrap(raw: bytes) -> dict[str, Any]:
    """Validate a private bootstrap archive and return the stored template."""
    if not isinstance(raw, (bytes, bytearray)) or not 0 < len(raw) <= MAX_TEMPLATE:
        raise TemplateError('bootstrap file size invalid')
    try:
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise TemplateError('bootstrap file is not JSON') from None
    if (
        not isinstance(data, dict)
        or data.get('format') != BOOTSTRAP_FORMAT
        or not isinstance(data.get('messages'), dict)
    ):
        raise TemplateError('unsupported bootstrap format')
    messages = data['messages']
    config_topic, config = _payload(messages, 'config')
    node_topic, node_setup = _payload(messages, 'nodeSetup')
    relay = _optional_payload(messages, 'configRelaySchedule')
    subscription = _optional_payload(messages, 'subscription')
    node = node_setup.get('node')
    device, endpoint = config.get('device'), config.get('endpoint')
    if not isinstance(node, dict) or not isinstance(device, dict) or not isinstance(endpoint, dict):
        raise TemplateError('startup identity missing')
    identity: dict[str, Any] = {
        'endpoint': node.get('endpoint'),
        'receiver': node.get('device'),
        'node': node.get('id'),
    }
    if not all(isinstance(v, str) and _ID.fullmatch(v) for v in identity.values()):
        raise TemplateError('invalid device identity')
    ident = p.DeviceIdentity(**identity)
    if (
        device.get('id') != ident.receiver
        or config_topic != ident.control_topic
        or node_topic != ident.control_topic
        or (relay and relay[0] != ident.control_topic)
        or (subscription and subscription[0] != '/subscription/' + ident.receiver)
    ):
        raise TemplateError('startup routes do not match identity')
    if endpoint.get('operationMode') != 'heating':
        raise TemplateError('only heating devices are supported')
    for key in ('device', 'macAddress', 'serialNo'):
        if not isinstance(node.get(key), str) or not node[key]:
            raise TemplateError('node identity incomplete')
    if not _MAC.fullmatch(node['macAddress']):
        raise TemplateError('node identity incomplete')
    for obj in (config, node_setup, relay and relay[1], subscription and subscription[1]):
        if obj:
            _no_secrets(obj)
    template = {
        'identity': identity,
        'config': config,
        'nodeSetup': node_setup,
        'configRelaySchedule': relay[1] if relay else None,
        'subscription': subscription[1] if subscription else None,
        'versions': {
            'receiver': str(device.get('version', '')),
            'hardware': str(device.get('hardwareVersion', '')),
            'node': str(node.get('version', '')),
        },
    }
    # Template file itself must stay small (stored in HA private storage).
    if len(_encode(template)) > MAX_TEMPLATE:
        raise TemplateError('bootstrap template too large')
    # Each startup message must fit one MQTT packet, with room for the state
    # overlay added on every connection; otherwise every connect would fail.
    for topic, obj in [(config_topic, config), (node_topic, node_setup)] + [m for m in (relay, subscription) if m]:
        if len(w.publish_packet(topic, _encode(obj))) > w.MAX_PACKET - STATE_ROOM:
            raise TemplateError('bootstrap message too large for the device')
    return template


def fresh_template(time_zone: str, mac: str | None = None, *, token=secrets.token_hex) -> dict[str, Any]:
    """Startup template for a factory-reset device, generated locally (no account, no file).

    Endpoint, receiver and thermostat ids are random: the device is told the endpoint id in
    ``/configure`` and takes the receiver id from the first ``config``. The thermostat's own
    hardware identity is learned from its first ``nodeSetup`` request (``learn_node``). No
    location and no schedule are sent; the device keeps its own program and reports its own state.

    The receiver version, hardware and MAC in ``config`` are placeholders the device accepts;
    they are not what the device runs, so ``versions`` stays empty here. The thermostat's
    firmware version is learned from its ``nodeSetup`` request like its MAC and serial number.
    """
    endpoint_id, receiver, node_id = token(12), token(12), token(12)
    topic = '/endpoint/' + endpoint_id

    def message(payload):
        return {'topic': topic, 'payload': payload, 'payload_b64': ''}

    mac = mac if isinstance(mac, str) and _MAC.fullmatch(mac) else '00:00:00:00:00:00'
    config = {
        'action': 'config',
        'device': {'id': receiver, 'macAddress': mac, 'version': '3.4.0', 'hardwareVersion': 'KKU1_230V'},
        'endpoint': {
            'homeTemperature': 21.0,
            'sleepTemperature': 18.0,
            'awayTemperature': 16.0,
            'customTemperature': 23.0,
            'targetTemperature': 21.0,
            'rollback': {},
            'rollbackAt': None,
            'option': 'home',
            'mode': 'schedule',
            'operationMode': 'heating',
            'schedulePresetType': 4,
            'openWindowDuration': 15,
            'openWindowEnable': True,
            'openWindowState': False,
            'timeZone': time_zone,
            'combiSettings': {'heating': True, 'cooling': False, 'pidWindowHigh': 0.2, 'pidWindowLow': 0.2},
        },
    }
    node = {
        'endpoint': endpoint_id,
        'id': node_id,
        'device': receiver,
        'macAddress': '00:00:00:00:00:00',
        'serialNo': 'pending',
        'name': 'thermostat',
        'version': '3.4.0',
        'details': None,
    }
    raw = json.dumps(
        {
            'format': BOOTSTRAP_FORMAT,
            'messages': {
                'config': message(config),
                'nodeSetup': message({'action': 'nodeSetup', 'node': node}),
                'subscription': {
                    'topic': '/subscription/' + receiver,
                    'payload_b64': '',
                    'payload': {'action': 'subscription', 'updates': {'combi': {'subscriptionLength': -1}}},
                },
            },
        }
    ).encode()
    template = import_bootstrap(raw)
    template['learn_node'] = True
    template['versions'] = {'receiver': '', 'hardware': '', 'node': ''}
    return template


# Fields copied from the device's own telemetry into the next ``config``.
_CONTROL = (
    'mode',
    'option',
    'operationMode',
    'targetTemperature',
    'rollback',
    'rollbackAt',
    'openWindowEnable',
    'openWindowDuration',
    'openWindowState',
    'schedulePresetType',
)
_PROFILE_KEYS = {k: k + 'Temperature' for k in p.PROFILES}
_SMALL_JSON = 512  # bytes; any single stored value larger than this is not replayed


def _valid(key: str, value: Any) -> bool:
    """Shape check for values that are stored and re-sent in every ``config``.

    The device (or a stale file) must not be able to grow the startup packet past
    the wire limit or replay wrong types on every reconnect.
    """
    if key in ('openWindowEnable', 'openWindowState'):
        return type(value) is bool
    if key in ('openWindowDuration', 'schedulePresetType'):
        return type(value) is int and 0 <= value <= 1440
    if key == 'targetTemperature' or key in _PROFILE_KEYS.values():
        return p.number(value, 5, 35)
    if key in ('mode', 'option', 'operationMode', 'rollbackAt'):
        return value is None or (isinstance(value, str) and len(value) <= 64)
    if key in ('heating', 'cooling'):  # combiSettings members
        return type(value) is bool
    if key in ('pidWindowLow', 'pidWindowHigh'):
        return p.number(value, 0, 5)
    if key == 'combiSettings':
        return isinstance(value, Mapping) and all(
            _valid(k, v) for k, v in value.items() if k in ('heating', 'cooling', 'pidWindowLow', 'pidWindowHigh')
        )
    try:
        return len(_encode(value)) <= _SMALL_JSON  # rollback, combiSettings members
    except (TypeError, ValueError):
        return False


def _valid_node(node: Any) -> bool:
    return (
        isinstance(node, Mapping)
        and isinstance(node.get('macAddress'), str)
        and bool(_MAC.fullmatch(node['macAddress']))
        and isinstance(node.get('serialNo'), str)
        and 0 < len(node['serialNo']) <= 64
    )


class DeviceState:
    """Last device-reported settings, persisted by the HA layer (no sensors)."""

    def __init__(self, identity: p.DeviceIdentity, stored: Mapping[str, Any] | None = None):
        self.identity = identity
        self.endpoint: dict[str, Any] = {}
        if isinstance(stored, Mapping) and isinstance(stored.get('endpoint'), Mapping):
            for key, value in stored['endpoint'].items():
                if (key in _CONTROL or key in _PROFILE_KEYS.values() or key == 'combiSettings') and _valid(key, value):
                    self.endpoint[key] = deepcopy(value)
        self.extra: dict[str, Any] = {}
        # Thermostat hardware identity learned from its first nodeSetup request (fresh-device setup).
        self.node: dict[str, str] | None = None
        if isinstance(stored, Mapping) and _valid_node(stored.get('node')):
            self.node = {k: stored['node'][k] for k in ('macAddress', 'serialNo')}
            version = stored['node'].get('version')
            if isinstance(version, str) and _VERSION.fullmatch(version):
                self.node['version'] = version
        # Settings that a sent but unconfirmed command may have changed. Older
        # versions ignore this key; the marker itself is in pending.json.
        names = stored.get('unconfirmed') if isinstance(stored, Mapping) else None
        self.unconfirmed = (
            frozenset(name for name in names if isinstance(name, str)) & p.SETTING_FIELDS
            if isinstance(names, list)
            else frozenset()
        )

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {'version': 1, 'endpoint': deepcopy(self.endpoint)}
        if self.node:
            out['node'] = dict(self.node)
        if self.unconfirmed:
            out['unconfirmed'] = sorted(self.unconfirmed)
        return out

    def update(self, action: str, data: Mapping[str, Any]) -> bool:
        before = deepcopy(self.endpoint)
        if action == 'deviceSetTemp':
            temps = data.get('targetTemperatures')
            if isinstance(temps, Mapping) and all(p.number(temps.get(k), 5, 35) for k in p.PROFILES):
                for profile, key in _PROFILE_KEYS.items():
                    self.endpoint[key] = temps[profile]
        elif action == 'telemetries' and self.identity.receiver_echo(data):
            for key in _CONTROL:
                if key in data:
                    value = data[key]
                    if key == 'rollbackAt' and value == '':
                        value = None
                    if _valid(key, value):
                        self.endpoint[key] = deepcopy(value)
            if isinstance(data.get('combiSettings'), Mapping):
                merged = dict(self.endpoint.get('combiSettings') or {})
                for key in ('heating', 'cooling', 'pidWindowLow', 'pidWindowHigh'):
                    if (
                        key in data['combiSettings']
                        and data['combiSettings'][key] is not None
                        and _valid(key, data['combiSettings'][key])
                    ):
                        merged[key] = data['combiSettings'][key]
                self.endpoint['combiSettings'] = merged
            prev_time = self.extra.get('time')
            for key in ('hasTime', 'time', 'calibration'):
                if key in data:
                    self.extra[key] = data[key]
            if 'time' in data and data['time'] != prev_time:
                # The device re-reports the same clock value in routine telemetry,
                # not only on connect. Re-anchor the reception moment only when the
                # value actually changes, so the offset to the HA clock stays fixed
                # within a session instead of drifting ~1 s per second.
                self.extra['time_received'] = _time.time()
        return self.endpoint != before


def _rollback_elapsed(value: Any) -> bool:
    """True when a stored ``rollbackAt`` lies in the past."""
    try:
        return p.parse_timestamp(value) <= p.datetime.now(p.timezone.utc)
    except (ValueError, AttributeError, TypeError):
        return False


class AutoStartup:
    """Startup provider for one enrolled device (template + live overlay)."""

    def __init__(self, template: Mapping[str, Any], state: DeviceState):
        self.identity = p.DeviceIdentity(**template['identity'])
        if state.identity != self.identity:
            raise ValueError('state identity mismatch')
        self.template, self.state = template, state
        self.learned = False
        self.subscription_topic = '/subscription/' + self.identity.receiver

    def combi_settings(self) -> dict[str, Any]:
        """combiSettings exactly as the startup ``config`` gives them to the device."""
        base = self.template['config']['endpoint'].get('combiSettings')
        stored = self.state.endpoint.get('combiSettings')
        return {**(base if isinstance(base, Mapping) else {}), **(stored if isinstance(stored, Mapping) else {})}

    def config(self, unknown: Collection[str] = ()) -> bytes:
        """The startup ``config`` with the settings the device reported last.

        ``unknown`` (protocol.SETTING_FIELDS) names settings that an unconfirmed
        write may have changed. They are left out: the stored value could be the
        old one and would undo the write, the written one would repeat it.
        """
        cfg = deepcopy(self.template['config'])
        endpoint = cfg['endpoint']
        stored = dict(self.state.endpoint)
        if _rollback_elapsed(stored.get('rollbackAt')):
            # The device ended its own ventilation while we were away: replay the
            # mode it returns to, never the finished ventilation.
            back = stored.get('rollback')
            if (
                stored.get('mode') == 'ventilation'
                and isinstance(back, Mapping)
                and back.get('mode') in ('schedule', 'manual')
            ):
                stored['mode'] = back['mode']
                if back.get('option') in p.PROFILES:
                    stored['option'] = back['option']
            stored['rollback'], stored['rollbackAt'] = {}, None
        for key, value in stored.items():
            if key == 'combiSettings' and isinstance(endpoint.get(key), dict) and isinstance(value, dict):
                endpoint[key] = {**endpoint[key], **value}
            else:
                endpoint[key] = deepcopy(value)
        for key in set(unknown) - {'operationMode'}:  # heating only, never written
            endpoint.pop(key, None)
            if isinstance(endpoint.get('combiSettings'), dict):
                endpoint['combiSettings'].pop(key, None)
        return _encode(cfg)

    def relay_schedule(self) -> bytes | None:
        msg = self.template.get('configRelaySchedule')
        return _encode(msg) if msg else None

    def subscription(self) -> bytes | None:
        msg = self.template.get('subscription')
        return _encode(msg) if msg else None

    def node_reply(self, request: Any) -> bytes | None:
        """Reply only to the enrolled thermostat; echo its current version/name."""
        if not isinstance(request, Mapping):
            return None
        node = deepcopy(self.template['nodeSetup']['node'])
        if self.template.get('learn_node') is True:
            # Fresh device: the thermostat's hardware identity is not known in advance. The first
            # request that names our receiver is adopted and stored; after that it must match.
            if self.state.node is None:
                if request.get('device') != self.identity.receiver or not _valid_node(request):
                    return None
                self.state.node = {'macAddress': request['macAddress'], 'serialNo': request['serialNo']}
                self.learned = True
            node.update(self.state.node)
        for key in ('device', 'macAddress', 'serialNo'):
            if not isinstance(request.get(key), str) or str(request[key]).lower() != str(node.get(key)).lower():
                return None
        version, thermostat = request.get('version'), self.state.node
        if (
            self.template.get('learn_node') is True
            and thermostat is not None
            and isinstance(version, str)
            and _VERSION.fullmatch(version)
            and thermostat.get('version') != version
        ):
            # The thermostat's own firmware version (shown in HA and diagnostics), kept with its identity.
            thermostat['version'] = version
            self.learned = True
        for key in ('version', 'name'):
            if isinstance(request.get(key), str) and 0 < len(request[key]) <= 64:
                node[key] = request[key]
        return _encode({'action': 'nodeSetup', 'node': node})
