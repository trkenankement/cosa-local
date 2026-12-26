"""End-to-end inside Home Assistant Core: config flow -> entry -> fake Cosa over TLS.

Run: pytest tests/ha  (needs homeassistant + pytest-homeassistant-custom-component)
"""

import asyncio
import hmac
import json
import socket
import ssl

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant import config_entries  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402

from custom_components.cosa_local.protocol_core import mqtt_wire as w  # noqa: E402
from tests.test_local_auto import E, R, N, NODE_REQ, PROFILES, PROGRAM, ID, bootstrap  # noqa: E402

DOMAIN = 'cosa_local'


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


async def device_login(port, password=b'device-secret'):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    r, wr = await asyncio.open_connection('127.0.0.1', port, ssl=ctx)
    body = (
        w.text_field('MQTT')
        + bytes((4, 0xC2, 0, 60))
        + w.text_field('cosa-client')
        + w.text_field(E)
        + w.field_bytes(password)
    )
    wr.write(w.packet(0x10, body))
    await wr.drain()
    return r, wr, await asyncio.wait_for(w.read_packet(r), 3)


async def test_flow_entry_and_live_device(hass, monkeypatch, socket_enabled):
    from pathlib import Path

    src = Path(hass.config.path('cosa_bootstrap.json'))
    await hass.async_add_executor_job(src.write_bytes, bootstrap())
    import shutil

    def request_cleanup():
        return (
            src.unlink(missing_ok=True),
            shutil.rmtree(hass.config.path('.storage'), ignore_errors=True),
        )

    port = free_port()
    import custom_components.cosa_local.device_store as ds

    original = ds.validate_profile

    def test_port(obj):  # listener on a free loopback port instead of 8883
        obj['port'] = port if obj.get('port') == 8883 else obj['port']
        return original(obj)

    monkeypatch.setattr(ds, 'validate_profile', test_port)
    import custom_components.cosa_local.config_flow as cf

    monkeypatch.setattr(
        cf,
        '_private_ipv4',
        lambda v: '127.0.0.1' if v == '127.0.0.1' else ValueError and (_ for _ in ()).throw(ValueError()),
    )
    # The port preflight accepts LAN addresses only; the listener here is on loopback.
    monkeypatch.setattr(
        cf, 'check_ports', lambda host, device=None: dict.fromkeys(('mqtt', 'dns_udp', 'dns_tcp', 'clock'), 'available')
    )

    result = await hass.config_entries.flow.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    assert result['type'] is FlowResultType.MENU
    assert result['menu_options'] == ['fresh', 'device', 'simulation', 'network_check']
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'device'})
    assert result['step_id'] == 'device'
    bad = await hass.config_entries.flow.async_configure(
        result['flow_id'], {'bootstrap': 'missing.json', 'host': '127.0.0.1', 'device_ip': ''}
    )
    assert bad['errors'] == {'bootstrap': 'bootstrap_missing'}
    result = await hass.config_entries.flow.async_configure(
        result['flow_id'], {'bootstrap': 'cosa_bootstrap.json', 'host': '127.0.0.1', 'device_ip': ''}
    )
    assert result['type'] is FlowResultType.CREATE_ENTRY, result
    assert result['data']['format'] == 3 and 'storage' in result['data']
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.state is config_entries.ConfigEntryState.LOADED
    climate = [s for s in hass.states.async_all('climate')][0]
    assert climate.state == 'unavailable'

    # Options menu for an automatic entry.
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert menu['step_id'] == 'connect'  # opened by the page right after setup (F02)
    hass.config_entries.options.async_abort(menu['flow_id'])
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert menu['type'] is FlowResultType.MENU and menu['step_id'] == 'init_waiting'
    assert menu['menu_options'] == ['native', 'pair', 'services', 'outdoor', 'gas', 'flow', 'control', 'history']
    history = await hass.config_entries.options.async_configure(menu['flow_id'], {'next_step_id': 'history'})
    assert history['step_id'] == 'history'
    await hass.config_entries.options.async_configure(
        history['flow_id'],
        {'history_minutes': '60', 'history_days': '90', 'history_enabled': True, 'history_outdoor': False},
    )
    # The dialog works with texts; the options keep their numbers.
    assert (entry.options['history_minutes'], entry.options['history_days']) == (60, 90)
    assert not entry.options['history_outdoor']
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    # No device IP: the pairing step carries the "first device is trusted" warning.
    pair = await hass.config_entries.options.async_configure(menu['flow_id'], {'next_step_id': 'pair'})
    assert pair['step_id'] == 'pair_unbound'
    refused = await hass.config_entries.options.async_configure(pair['flow_id'], {'confirm': False})
    assert refused['step_id'] == 'pair_unbound' and refused['errors'] == {'base': 'acknowledge_required'}
    # Without a device IP the window does not open by itself (docs/kurulum.md): open it here.
    assert entry.runtime_data.diagnostics()['pairing_open'] is False
    opened = await hass.config_entries.options.async_configure(pair['flow_id'], {'confirm': True})
    assert opened['type'] is FlowResultType.SHOW_PROGRESS and opened['progress_action'] == 'wait_pairing'
    assert entry.runtime_data.diagnostics()['pairing_open'] is True
    hass.config_entries.options.async_abort(opened['flow_id'])  # closing the dialog closes the window too
    assert entry.runtime_data.diagnostics()['pairing_open'] is False
    # The imported startup file is still in /config: Repairs asks the owner to delete it.
    from homeassistant.helpers import issue_registry as ir

    assert result['data']['bootstrap'] == 'cosa_bootstrap.json'
    issue = ir.async_get(hass).async_get_issue(DOMAIN, 'bootstrap_file_' + entry.entry_id)
    assert issue is not None and issue.translation_placeholders == {'file': 'cosa_bootstrap.json'}
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    form = await hass.config_entries.options.async_configure(menu['flow_id'], {'next_step_id': 'native'})
    assert form['step_id'] == 'native'
    bad = await hass.config_entries.options.async_configure(
        form['flow_id'], {'ssid': 'x', 'password': 'y', 'bssid': 'zz', 'confirm': True}
    )
    assert bad['errors'] == {'bssid': 'invalid_bssid', 'password': 'retype_password'}
    refused = await hass.config_entries.options.async_configure(
        form['flow_id'], {'ssid': 'x', 'password': 'y', 'bssid': '00:11:22:33:44:55', 'confirm': False}
    )
    assert refused['errors'] == {'base': 'wifi_mode_required', 'password': 'retype_password'}
    defaults = {str(key): key.default() for key in refused['data_schema'].schema}
    assert defaults['ssid'] == 'x' and defaults['bssid'] == '00:11:22:33:44:55' and defaults['password'] == ''
    # More than one device answered: its own reason, not "Setup failed".
    from custom_components.cosa_local.protocol_core.esptouch import MultipleAnswersError

    for outcome in ({'result': 'conflict'}, MultipleAnswersError('more than one device answered ESPTouch')):

        async def conflict(ssid, password, bssid, host, timeout=90, outcome=outcome):
            await asyncio.sleep(0.05)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        monkeypatch.setattr(entry.runtime_data, 'native_setup', conflict)
        menu = await hass.config_entries.options.async_init(entry.entry_id)
        form = await hass.config_entries.options.async_configure(menu['flow_id'], {'next_step_id': 'native'})
        progress = await hass.config_entries.options.async_configure(
            form['flow_id'], {'ssid': 'Home', 'password': 'pw', 'bssid': '00:11:22:33:44:55', 'confirm': True}
        )
        await hass.async_block_till_done(wait_background_tasks=True)
        done = await hass.config_entries.options.async_configure(progress['flow_id'])
        # Back in the form with the reason; the password must be typed again.
        assert done['type'] is FlowResultType.FORM and done['errors'] == {
            'base': 'native_conflict',
            'password': 'retype_password',
        }, done
        assert {str(key): key.default() for key in done['data_schema'].schema} == {
            'ssid': 'Home',
            'password': '',
            'open_network': False,
            'bssid': '00:11:22:33:44:55',
            'confirm': False,
        }
    calls = []

    async def fake_native(ssid, password, bssid, host, timeout=90):
        calls.append((ssid, bssid, host))
        entry.runtime_data.open_pairing()  # as the real one does
        await asyncio.sleep(0.05)
        return {'result': 'configured', 'device_ip': '192.168.0.50'}

    monkeypatch.setattr(entry.runtime_data, 'native_setup', fake_native)
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    form = await hass.config_entries.options.async_configure(menu['flow_id'], {'next_step_id': 'native'})
    progress = await hass.config_entries.options.async_configure(
        form['flow_id'], {'ssid': 'Home', 'password': 'pw', 'bssid': '00:11:22:33:44:55', 'confirm': True}
    )
    assert progress['type'] is FlowResultType.SHOW_PROGRESS
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()
    # The same dialog goes on until the device has really connected.
    waiting = await hass.config_entries.options.async_configure(progress['flow_id'])
    assert waiting['type'] is FlowResultType.SHOW_PROGRESS and waiting['progress_action'] == 'wait_device', waiting
    assert calls == [('Home', '00:11:22:33:44:55', '127.0.0.1')]

    # Fake Cosa: first login pairs, then the startup sequence and live state.
    r, wr, ack = await device_login(port)
    assert ack == (0x20, b'\x00\x00')
    subs = (ID.control_topic, '/remote/' + E, '/device/' + R, '/subscription/' + R)
    wr.write(w.packet(0x82, b'\x00\x01' + b''.join(w.text_field(t) + b'\x00' for t in subs)))
    await wr.drain()
    seen = []
    for _ in range(4):
        head, body = await asyncio.wait_for(w.read_packet(r), 3)
        if head >> 4 == 3:
            seen.append(json.loads(w.parse_publish(head, body)[1])['action'])
    assert seen == ['config', 'configRelaySchedule', 'subscription']

    def pub(topic, obj):
        return wr.write(w.publish_packet(topic, json.dumps(obj).encode()))

    pub('/node/' + E, {'action': 'nodeSetup', 'node': NODE_REQ})
    head, body = await asyncio.wait_for(w.read_packet(r), 3)
    assert json.loads(w.parse_publish(head, body)[1])['action'] == 'nodeSetup'
    pub(
        ID.telemetry_topic,
        {
            'action': 'telemetries',
            'telemetries': {
                'endpoint': E,
                'currentMaster': R,
                'mode': 'manual',
                'option': 'home',
                'operationMode': 'heating',
                'targetTemperature': 22.0,
                'rollback': {},
                'rollbackAt': '',
                'openWindowState': False,
                'openWindowEnable': True,
                'openWindowDuration': 15,
                'combiState': 'on',
                'pairState': 'connected',
                'failState': 'false',
                'hasTime': 'nuvia',
                'time': 1796588509,
            },
        },
    )
    pub(ID.telemetry_topic, {'action': 'deviceSetTemp', 'targetTemperatures': PROFILES})
    pub(
        ID.telemetry_topic,
        {'action': 'telemetries', 'telemetries': {'schedule': PROGRAM, 'schedulePresetType': 4, 'endpoint': E}},
    )
    pub(
        ID.telemetry_topic,
        {
            'action': 'telemetries',
            'telemetries': {'temperature': 21.4, 'humidity': 50.0, 'powerSource': 'battery', 'node': N, 'endpoint': E},
        },
    )
    await wr.drain()
    for _ in range(40):
        await asyncio.sleep(0.1)
        await hass.async_block_till_done()
        if hass.states.get(climate.entity_id).state == 'heat':
            break
    state = hass.states.get(climate.entity_id)
    assert state.state == 'heat'
    await asyncio.sleep(1.1)
    await hass.async_block_till_done()
    done = await hass.config_entries.options.async_configure(waiting['flow_id'])
    assert done['type'] is FlowResultType.ABORT and done['reason'] == 'connected', done
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert menu['step_id'] == 'init_ready'
    assert state.attributes['current_temperature'] == 21.4
    assert state.attributes['target_temp_step'] == 0.1 and state.attributes['max_temp'] == 32
    assert state.attributes['hvac_action'] == 'heating'
    source = [s for s in hass.states.async_all('sensor') if s.state == 'nuvia']
    assert source, 'time source sensor'

    from homeassistant.components.climate import ClimateEntityFeature

    async def mode_report(mode, option, target):
        pub(
            ID.telemetry_topic,
            {
                'action': 'telemetries',
                'telemetries': {
                    'endpoint': E,
                    'mode': mode,
                    'option': option,
                    'operationMode': 'heating',
                    'targetTemperature': target,
                },
            },
        )
        await wr.drain()
        for _ in range(30):
            await asyncio.sleep(0.05)
            await hass.async_block_till_done()
            current = hass.states.get(climate.entity_id).attributes
            if current.get('preset_mode') == (option if mode == 'manual' else 'schedule'):
                return current
        pytest.fail('Climate did not reflect device mode')

    # Native dial starts in schedule/Sleep and must use two confirmed commands.
    scheduled = await mode_report('schedule', 'sleep', PROFILES['sleep'])
    assert scheduled['temperature'] == PROFILES['sleep']
    assert scheduled['supported_features'] & ClimateEntityFeature.TARGET_TEMPERATURE
    call = hass.async_create_task(
        hass.services.async_call(
            'climate', 'set_temperature', {'entity_id': climate.entity_id, 'temperature': 22.4}, blocking=True
        )
    )
    head, body = await asyncio.wait_for(w.read_packet(r), 3)
    cmd = json.loads(w.parse_publish(head, body)[1])
    expected_profiles = {**PROFILES, 'custom': 22.4}
    assert {k: v for k, v in cmd['updates'].items() if k != 'updatedAt'} == {
        f'{key}Temperature': value for key, value in expected_profiles.items()
    }

    def echo(mode, option, target):
        pub(ID.telemetry_topic, {'action': 'deviceSetTemp', 'targetTemperatures': expected_profiles})
        pub(
            ID.telemetry_topic,
            {
                'action': 'telemetries',
                'telemetries': {
                    'endpoint': E,
                    'mode': mode,
                    'option': option,
                    'operationMode': 'heating',
                    'targetTemperature': target,
                },
            },
        )

    echo('schedule', 'sleep', PROFILES['sleep'])
    await wr.drain()
    head, body = await asyncio.wait_for(w.read_packet(r), 3)
    mode_update = json.loads(w.parse_publish(head, body)[1])['updates']
    assert mode_update['mode'] == 'manual' and mode_update['option'] == 'custom'
    assert 'schedule' not in mode_update
    echo('manual', 'custom', 22.4)
    await wr.drain()
    await asyncio.wait_for(call, 5)
    await hass.async_block_till_done()
    assert hass.states.get(climate.entity_id).attributes['temperature'] == 22.4
    assert hass.states.get(climate.entity_id).attributes['preset_mode'] == 'custom'
    assert entry.runtime_data.snapshot().program.encode() == PROGRAM
    assert dict(entry.runtime_data.snapshot().profiles) == expected_profiles

    # Flow temperature: options form, sensor, and the optional boiler number.
    writes = []

    async def set_value(call):
        writes.append(dict(call.data))

    hass.services.async_register('number', 'set_value', set_value)
    hass.states.async_set('sensor.out', '2.0', {'unit_of_measurement': '°C'})
    hass.states.async_set('number.boiler', '70', {'unit_of_measurement': '°C', 'min': 35, 'max': 80})
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    form = await hass.config_entries.options.async_configure(menu['flow_id'], {'next_step_id': 'flow'})
    bad = await hass.config_entries.options.async_configure(
        form['flow_id'], {'flow_min_flow': 60, 'flow_max_flow': 40, 'flow_advanced': {}}
    )
    assert bad['errors'] == {'flow_max_flow': 'flow_limits_swapped'}
    bad = await hass.config_entries.options.async_configure(
        form['flow_id'],
        {'flow_output_entity': 'number.boiler', 'flow_min_flow': 21, 'flow_max_flow': 32, 'flow_advanced': {}},
    )
    assert bad['errors'] == {'flow_output_entity': 'invalid_flow_output'}
    # The outdoor source has its own step; the boiler form no longer carries it and keeps it.
    outdoor_menu = await hass.config_entries.options.async_init(entry.entry_id)
    outdoor_form = await hass.config_entries.options.async_configure(
        outdoor_menu['flow_id'], {'next_step_id': 'outdoor'}
    )
    assert outdoor_form['step_id'] == 'outdoor'
    done = await hass.config_entries.options.async_configure(outdoor_form['flow_id'], {'outdoor_entity': 'sensor.out'})
    assert done['type'] is FlowResultType.CREATE_ENTRY and entry.options['outdoor_entity'] == 'sensor.out'
    await hass.async_block_till_done()
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    form = await hass.config_entries.options.async_configure(menu['flow_id'], {'next_step_id': 'flow'})
    assert 'outdoor_entity' not in {str(k) for k in form['data_schema'].schema}
    saved_options = await hass.config_entries.options.async_configure(
        form['flow_id'],
        {'flow_output_entity': 'number.boiler', 'flow_min_flow': 30, 'flow_max_flow': 65, 'flow_advanced': {}},
    )
    assert saved_options['type'] is FlowResultType.CREATE_ENTRY
    assert entry.options['outdoor_entity'] == 'sensor.out'
    await hass.async_block_till_done()
    await entry.runtime_data.flow_advisor.tick()
    assert not writes  # a reload must not bypass the ten-minute cooldown
    entry.runtime_data.flow_advisor.written_at -= 601
    await entry.runtime_data.flow_advisor.tick()
    report = entry.runtime_data.flow_report
    assert 30 <= report['flow'] <= 65 and report['outdoor'] == 2.0
    assert writes == [{'entity_id': 'number.boiler', 'value': report['flow']}]
    entry.runtime_data.refresh()
    await hass.async_block_till_done()
    assert [s for s in hass.states.async_all('sensor') if s.attributes.get('method') == 'radiator']

    # A program that uses Custom: a new target changes the active profile's
    # temperature in one command, without touching the mode or the program.
    await mode_report('schedule', 'sleep', PROFILES['sleep'])
    program = '5' + PROGRAM[1:]
    pub(
        ID.telemetry_topic,
        {'action': 'telemetries', 'telemetries': {'schedule': program, 'schedulePresetType': 4, 'endpoint': E}},
    )
    await wr.drain()
    for _ in range(30):
        await asyncio.sleep(0.05)
        if entry.runtime_data.snapshot().program.encode() == program:
            break
    entry.runtime_data.refresh()
    await hass.async_block_till_done()
    attrs = hass.states.get(climate.entity_id).attributes
    assert attrs['temperature'] == PROFILES['sleep']
    assert attrs['supported_features'] & ClimateEntityFeature.TARGET_TEMPERATURE
    call = hass.async_create_task(
        hass.services.async_call(
            'climate', 'set_temperature', {'entity_id': climate.entity_id, 'temperature': 18.4}, blocking=True
        )
    )
    head, body = await asyncio.wait_for(w.read_packet(r), 3)
    updates = json.loads(w.parse_publish(head, body)[1])['updates']
    expected_profiles['sleep'] = 18.4
    assert {k: v for k, v in updates.items() if k != 'updatedAt'} == {
        f'{key}Temperature': value for key, value in expected_profiles.items()
    }
    echo('schedule', 'sleep', 18.4)
    await wr.drain()
    await asyncio.wait_for(call, 5)
    await hass.async_block_till_done()
    attrs = hass.states.get(climate.entity_id).attributes
    assert (attrs['temperature'], attrs['preset_mode']) == (18.4, 'schedule')
    assert dict(entry.runtime_data.snapshot().profiles) == expected_profiles
    assert entry.runtime_data.snapshot().program.encode() == program

    # Diagnostics: Boolean status plus allow-listed, non-identifying details.
    from custom_components.cosa_local.diagnostics import async_get_config_entry_diagnostics

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag['paired'] and diag['live_ready']
    details = {
        'integration_version',
        'entry_kind',
        'entry_format',
        'receiver_firmware',
        'thermostat_firmware',
        'hardware_version',
    }
    assert all(type(v) is bool for k, v in diag.items() if k not in details)
    assert (diag['entry_kind'], diag['entry_format'], diag['receiver_firmware'], diag['hardware_version']) == (
        'device',
        3,
        '3.4.0',
        'KKU1_230V',
    )
    assert (
        diag['integration_version']
        == json.loads((Path(__file__).resolve().parents[2] / 'custom_components/cosa_local/manifest.json').read_text())[
            'version'
        ]
    )
    assert E not in repr(diag) and R not in repr(diag) and N not in repr(diag)

    directory = entry.runtime_data.device_store.directory
    wr.close()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    # State and pairing persisted privately for the next start.
    store = ds.DeviceStore(directory)
    profile = await hass.async_add_executor_job(store.load)
    assert profile['login']['client_id'] == 'cosa-client'
    assert profile['peer'] is None  # 2.0.0 and earlier ask for a new pairing instead of refusing the entry
    saved = await hass.async_add_executor_job(store.load_state)
    assert saved['endpoint']['homeTemperature'] == PROFILES['home']
    assert saved['endpoint']['customTemperature'] == 22.4

    # Updated from 2.0.0: the paired device logs in without any help, and its login is renewed.
    def profile_of_an_earlier_version():
        salt, data = b'k' * 32, w.text_field(E) + w.field_bytes(b'device-secret')
        old = {
            **{key: value for key, value in profile.items() if key != 'login'},
            'peer': {
                'client_id': 'cosa-client',
                'credential_digest_sha256': hmac.new(salt, data, 'sha256').hexdigest(),
                'credential_salt': salt.hex(),
            },
        }
        ds.write_private(directory, 'device.json', json.dumps(old).encode())

    await hass.async_add_executor_job(profile_of_an_earlier_version)
    for start in ('updated', 'restarted'):
        assert await hass.config_entries.async_setup(entry.entry_id), start
        runtime = entry.runtime_data
        assert not runtime.diagnostics()['pairing_open']
        _reader, refused, ack = await device_login(port, b'other-secret')
        assert ack == (0x20, b'\x00\x05')
        refused.close()
        _reader, wr, ack = await device_login(port)
        assert ack == (0x20, b'\x00\x00')
        wr.close()
        assert await hass.config_entries.async_unload(entry.entry_id)
        renewed = await hass.async_add_executor_job(store.load)
        assert renewed['peer'] is None
        assert ds.DeviceStore.peer_auth(renewed).accepts(w.Connect('cosa-client', E, b'device-secret', 60))
    assert await hass.async_add_executor_job(store.load_state) == saved
    await hass.async_add_executor_job(request_cleanup)


async def test_device_form_checks_address_and_mqtt_port(hass, monkeypatch):
    import custom_components.cosa_local.config_flow as cf

    monkeypatch.setattr(cf, '_private_ipv4', lambda v: v)
    ports = {'mqtt': 'in_use', 'dns_udp': 'available', 'dns_tcp': 'available', 'clock': 'available'}
    monkeypatch.setattr(cf, 'check_ports', lambda host, device=None: dict(ports))
    result = await hass.config_entries.flow.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'device'})
    form = {'bootstrap': 'missing.json', 'host': '192.168.1.2', 'device_ip': ''}
    result = await hass.config_entries.flow.async_configure(result['flow_id'], form)
    assert result['errors'] == {'host': 'mqtt_port_busy'}
    ports['mqtt'] = 'address_unavailable'
    result = await hass.config_entries.flow.async_configure(result['flow_id'], form)
    assert result['errors'] == {'host': 'address_not_on_host'}
    ports['mqtt'] = 'available'
    result = await hass.config_entries.flow.async_configure(result['flow_id'], form)
    assert result['errors'] == {'bootstrap': 'bootstrap_missing'}


async def test_service_port_issue_created_and_removed(hass):
    from types import SimpleNamespace
    from homeassistant.helpers import issue_registry as ir
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from custom_components.cosa_local import service_issue

    entry = MockConfigEntry(domain=DOMAIN, data={})
    runtime = SimpleNamespace(services=SimpleNamespace(status={'dns_error': False, 'clock_error': True}))
    remove = service_issue(hass, entry, runtime)
    registry = ir.async_get(hass)
    issue = registry.async_get_issue(DOMAIN, 'service_port_' + entry.entry_id)
    assert issue is not None and issue.translation_placeholders == {'ports': '80'}
    remove()
    assert registry.async_get_issue(DOMAIN, 'service_port_' + entry.entry_id) is None
    runtime.services.status['clock_error'] = False
    assert service_issue(hass, entry, runtime) is None
    assert service_issue(hass, entry, SimpleNamespace(services=None)) is None


async def entry_from_startup_file(hass, name='my_cosa.json'):
    """An entry with a private copy of the synthetic startup file."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from custom_components.cosa_local.device_store import DeviceStore
    from custom_components.cosa_local.private import create_entry_directory, entry_directory
    from custom_components.cosa_local.protocol_core.bootstrap import import_bootstrap

    def create():
        token = create_entry_directory(hass.config.config_dir)
        DeviceStore(entry_directory(hass.config.config_dir, token)).create(import_bootstrap(bootstrap()), '192.168.1.5')
        return token

    token = await hass.async_add_executor_job(create)
    return MockConfigEntry(domain=DOMAIN, data={'kind': 'device', 'storage': token, 'format': 3, 'bootstrap': name})


async def test_bootstrap_file_issue_created_and_cleared(hass, monkeypatch):
    from datetime import timedelta
    from pathlib import Path
    from types import SimpleNamespace
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed
    from custom_components.cosa_local import bootstrap_issue

    path = Path(hass.config.path('my_cosa.json'))
    await hass.async_add_executor_job(path.write_bytes, bootstrap())
    entry = await entry_from_startup_file(hass)
    remove = await bootstrap_issue(hass, entry, SimpleNamespace(auto=object()))
    try:
        registry = ir.async_get(hass)
        issue = registry.async_get_issue(DOMAIN, 'bootstrap_file_' + entry.entry_id)
        assert issue is not None and issue.translation_placeholders == {'file': 'my_cosa.json'}
        assert issue.translation_key == 'bootstrap_file_left'
        await hass.async_add_executor_job(path.unlink)
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
        # Interval callbacks run as background tasks; the check reads the folder in the executor.
        await hass.async_block_till_done(wait_background_tasks=True)
        assert registry.async_get_issue(DOMAIN, 'bootstrap_file_' + entry.entry_id) is None
    finally:
        remove()  # also on failure: no lingering 5-minute timer
    # A check still reading the folder when the entry unloads does not bring the issue back.
    await hass.async_add_executor_job(path.write_bytes, bootstrap())
    remove = await bootstrap_issue(hass, entry, SimpleNamespace(auto=object()))
    assert registry.async_get_issue(DOMAIN, 'bootstrap_file_' + entry.entry_id) is not None
    await hass.async_add_executor_job(path.unlink)
    read = hass.loop.create_future()  # the folder read, finished by hand below
    executor = hass.async_add_executor_job
    monkeypatch.setattr(
        hass,
        'async_add_executor_job',
        lambda target, *args: read if target.__name__ == 'leftover_bootstrap' else executor(target, *args),
    )
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=12))
    remove()
    read.set_result('cosa_bootstrap.json')  # another leftover appeared meanwhile
    await hass.async_block_till_done(wait_background_tasks=True)
    assert registry.async_get_issue(DOMAIN, 'bootstrap_file_' + entry.entry_id) is None
    assert await bootstrap_issue(hass, entry, SimpleNamespace(auto=None)) is None


async def test_bootstrap_file_repair_flow_deletes_the_file(hass, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from homeassistant.components.repairs import repairs_flow_manager
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.setup import async_setup_component
    from custom_components.cosa_local import bootstrap_issue

    hass.config.components.add(DOMAIN)  # loaded, so Repairs uses its repairs platform
    assert await async_setup_component(hass, 'repairs', {})
    path = Path(hass.config.path('my_cosa.json'))
    await hass.async_add_executor_job(path.write_bytes, bootstrap())
    entry = await entry_from_startup_file(hass)
    entry.add_to_hass(hass)
    entry.runtime_data = SimpleNamespace(auto=object())
    remove = await bootstrap_issue(hass, entry, entry.runtime_data)
    issue_id = 'bootstrap_file_' + entry.entry_id
    registry = ir.async_get(hass)
    manager = repairs_flow_manager(hass)
    try:
        assert registry.async_get_issue(DOMAIN, issue_id).is_fixable
        result = await manager.async_init(DOMAIN, context={'issue_id': issue_id})
        assert result['type'] == 'form' and result['step_id'] == 'confirm'
        assert result['description_placeholders'] == {'file': 'my_cosa.json'}
        result = await manager.async_configure(result['flow_id'], {})
        assert result['type'] == 'create_entry'
        assert not await hass.async_add_executor_job(path.exists)
        assert registry.async_get_issue(DOMAIN, issue_id) is None
        # A file put back later raises the notice again.
        await hass.async_add_executor_job(path.write_bytes, bootstrap())
        await entry.runtime_data.bootstrap_issue_check()
        assert registry.async_get_issue(DOMAIN, issue_id) is not None

        # A file that cannot be deleted keeps the form open with an error.
        def refuse(*args, **kwargs):
            raise PermissionError

        result = await manager.async_init(DOMAIN, context={'issue_id': issue_id})
        with monkeypatch.context() as patch:
            patch.setattr('custom_components.cosa_local.bootstrap_file.os.unlink', refuse)
            result = await manager.async_configure(result['flow_id'], {})
        assert result['type'] == 'form' and result['errors'] == {'base': 'delete_failed'}
        assert registry.async_get_issue(DOMAIN, issue_id) is not None
        # Replaced since the notice: the other file stays and the notice goes.
        other = bootstrap().replace(E.encode(), b'9' * 24)
        await hass.async_add_executor_job(path.write_bytes, other)
        result = await manager.async_configure(result['flow_id'], {})
        assert (result['type'], result['reason']) == ('abort', 'file_changed')
        assert await hass.async_add_executor_job(path.read_bytes) == other
        assert registry.async_get_issue(DOMAIN, issue_id) is None
    finally:
        remove()


@pytest.mark.parametrize(
    ('name', 'content'),
    [
        ('cosa_bootstrap.json', b'{}'),  # not a startup file
        ('cosa_bootstrap.json', bootstrap().replace(E.encode(), b'9' * 24)),  # another device's
        (None, bootstrap()),  # set up without a file
    ],
)
async def test_startup_file_that_was_not_imported_raises_no_notice(hass, name, content):
    from pathlib import Path
    from types import SimpleNamespace
    from homeassistant.helpers import issue_registry as ir
    from custom_components.cosa_local import bootstrap_issue
    from custom_components.cosa_local.repairs import BootstrapFileFlow

    path = Path(hass.config.path('cosa_bootstrap.json'))
    await hass.async_add_executor_job(path.write_bytes, content)
    entry = await entry_from_startup_file(hass, name)
    entry.add_to_hass(hass)
    entry.runtime_data = SimpleNamespace(auto=object())
    remove = await bootstrap_issue(hass, entry, entry.runtime_data)
    try:
        assert ir.async_get(hass).async_get_issue(DOMAIN, 'bootstrap_file_' + entry.entry_id) is None
        if name is not None:  # a dialog left open from an earlier version does not delete it either
            flow = BootstrapFileFlow(entry.entry_id)
            flow.hass = hass
            assert (await flow.async_step_confirm({}))['reason'] == 'file_changed'
        assert await hass.async_add_executor_job(path.read_bytes) == content
    finally:
        if remove is not None:
            remove()


@pytest.mark.parametrize(
    ('oldest', 'days', 'asked'), [(40, 30, True), (20, 30, False), (400, 36500, False), (None, 7, True)]
)
async def test_shorter_retention_is_confirmed_first(hass, oldest, days, asked):
    """oldest: age of the first record in days; None: the records are not readable."""
    import time
    from types import SimpleNamespace
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from custom_components.cosa_local.statistics import LocalStatistics

    statistics = LocalStatistics()
    now = time.time()
    if oldest is not None:
        statistics.hours = {int(now // 3600 - oldest * 24) * 3600: [0.0], int(now // 3600) * 3600: [0.0]}
    entry = MockConfigEntry(
        domain=DOMAIN,
        state=config_entries.ConfigEntryState.LOADED,
        data={'kind': 'device'},
        options={'flow_method': 'sat', 'history_minutes': 30},
    )
    entry.add_to_hass(hass)
    entry.runtime_data = SimpleNamespace(
        auto=object(), diagnostics=dict, statistics=None if oldest is None else statistics
    )
    options = hass.config_entries.options
    menu = await options.async_init(entry.entry_id)
    form = await options.async_configure(menu['flow_id'], {'next_step_id': 'history'})
    assert {str(key): key.default() for key in form['data_schema'].schema} == {
        'history_enabled': True,
        'history_outdoor': True,
        'history_minutes': '30',
        'history_days': '36500',
    }
    answer = {'history_enabled': True, 'history_outdoor': True, 'history_minutes': '60', 'history_days': str(days)}
    result = await options.async_configure(form['flow_id'], answer)
    if asked:
        assert result['type'] is FlowResultType.MENU and result['step_id'] == 'history_confirm'
        assert entry.options == {'flow_method': 'sat', 'history_minutes': 30}  # nothing saved yet
        from homeassistant.util import dt as dt_util

        cutoff = int(now // 3600) * 3600 - days * 86400
        assert result['description_placeholders'] == {
            'date': dt_util.as_local(dt_util.utc_from_timestamp(cutoff)).strftime('%Y-%m-%d %H:%M')
        }
        back = await options.async_configure(result['flow_id'], {'next_step_id': 'history'})
        assert back['step_id'] == 'history' and entry.options['history_minutes'] == 30
        assert {str(key): key.default() for key in back['data_schema'].schema}['history_days'] == str(days)
        await options.async_configure(back['flow_id'], answer)
        result = await options.async_configure(back['flow_id'], {'next_step_id': 'history_apply'})
    assert result['type'] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        'flow_method': 'sat',
        'history_enabled': True,
        'history_outdoor': True,
        'history_minutes': 60,
        'history_days': days,
    }


async def test_remove_entry_deletes_private_storage(hass):
    from homeassistant.helpers.storage import Store
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from custom_components.cosa_local import async_remove_entry
    from custom_components.cosa_local.private import create_entry_directory, entry_directory

    config = hass.config.config_dir
    token = await hass.async_add_executor_job(create_entry_directory, config)
    path = await hass.async_add_executor_job(entry_directory, config, token)
    entry = MockConfigEntry(domain=DOMAIN, data={'kind': 'device', 'storage': token, 'format': 3})
    store = Store(hass, 1, f'cosa_local_flow.{entry.entry_id}', private=True)
    await store.async_save({'trim': 1})
    await async_remove_entry(hass, entry)
    assert not path.exists()
    assert await Store(hass, 1, f'cosa_local_flow.{entry.entry_id}').async_load() is None
    await async_remove_entry(hass, entry)  # second call: nothing left, no error


async def test_reconfigure_changes_listen_address(hass, monkeypatch):
    from unittest.mock import AsyncMock
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    import custom_components.cosa_local as integration
    import custom_components.cosa_local.config_flow as cf
    from custom_components.cosa_local.device_store import DeviceStore
    from custom_components.cosa_local.private import create_entry_directory, entry_directory
    from custom_components.cosa_local.protocol_core.bootstrap import import_bootstrap

    config = hass.config.config_dir
    token = await hass.async_add_executor_job(create_entry_directory, config)
    path = await hass.async_add_executor_job(entry_directory, config, token)
    store = DeviceStore(path)
    await hass.async_add_executor_job(lambda: store.create(import_bootstrap(bootstrap()), '192.168.1.10'))
    entry = MockConfigEntry(domain=DOMAIN, unique_id=E, data={'kind': 'device', 'storage': token, 'format': 3})
    entry.add_to_hass(hass)
    # The reload after the change must not bind sockets in this test.
    monkeypatch.setattr(integration, 'async_setup_entry', AsyncMock(return_value=True))
    monkeypatch.setattr(integration, 'async_unload_entry', AsyncMock(return_value=True))
    ports = {'mqtt': 'address_unavailable', 'dns_udp': 'available', 'dns_tcp': 'available', 'clock': 'available'}
    monkeypatch.setattr(cf, 'check_ports', lambda host, device=None: dict(ports))

    result = await entry.start_reconfigure_flow(hass)
    assert result['type'] is FlowResultType.FORM and result['step_id'] == 'reconfigure'
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'host': '198.18.0.1'})
    assert result['errors'] == {'host': 'invalid_address'}
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'host': '192.168.1.20'})
    assert result['errors'] == {'host': 'address_not_on_host'}
    ports['mqtt'] = 'in_use'
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'host': '192.168.1.20'})
    assert result['errors'] == {'host': 'mqtt_port_busy'}
    ports['mqtt'] = 'available'
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'host': '192.168.1.20'})
    assert result['type'] is FlowResultType.ABORT and result['reason'] == 'reconfigure_successful'
    await hass.async_block_till_done()
    profile = await hass.async_add_executor_job(store.load)
    assert profile['host'] == '192.168.1.20'
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()


async def test_reconfigure_refuses_other_entries(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain=DOMAIN, data={'kind': 'simulation', 'storage': 'f' * 32})
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result['type'] is FlowResultType.ABORT and result['reason'] == 'reconfigure_unsupported'


async def test_listen_address_issue(hass):
    from homeassistant.helpers import issue_registry as ir
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from custom_components.cosa_local import listen_address_issue

    entry = MockConfigEntry(domain=DOMAIN, data={})
    registry = ir.async_get(hass)
    listen_address_issue(hass, entry, True)
    issue = registry.async_get_issue(DOMAIN, 'listen_address_' + entry.entry_id)
    assert issue is not None and issue.translation_key == 'listen_address_unavailable'
    listen_address_issue(hass, entry, False)
    assert registry.async_get_issue(DOMAIN, 'listen_address_' + entry.entry_id) is None


@pytest.mark.parametrize(
    ('failure', 'state', 'key'),
    [
        (OSError(98, 'synthetic'), 'setup_retry', 'port_in_use'),
        (OSError(99, 'synthetic'), 'setup_retry', 'listen_address_unavailable'),
        (OSError(5, 'synthetic'), 'setup_retry', 'setup_failed'),
        ('store', 'setup_error', 'store_invalid'),
        ('enrollment', 'setup_error', 'store_invalid'),
    ],
)
async def test_setup_failure_is_translated(hass, monkeypatch, failure, state, key):
    import errno
    import custom_components.cosa_local.ha_runtime as ha_runtime
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from custom_components.cosa_local.device_store import StoreError
    from custom_components.cosa_local.private import EntryStoreError

    assert (errno.EADDRINUSE, errno.EADDRNOTAVAIL) == (98, 99)  # Linux numbers above
    error = {
        'store': StoreError('device profile corrupt'),
        'enrollment': EntryStoreError('Invalid storage reference'),
    }.get(failure, failure)

    async def fail(*args):
        raise error

    monkeypatch.setattr(ha_runtime, 'create_runtime', fail)
    entry = MockConfigEntry(domain=DOMAIN, data={'kind': 'device', 'storage': 'f' * 32, 'format': 3})
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState(state)
    assert entry.error_reason_translation_key == key
    # No private detail of the underlying error reaches the shown reason.
    assert 'synthetic' not in (entry.reason or '') and 'corrupt' not in (entry.reason or '')


async def test_entity_id_change_is_taken_over_in_place(hass, monkeypatch):
    """Home Assistant 2026.12 changes a renamed entity id in place for entity
    classes that define async_entity_id_changed; the others are still removed
    and added again until 2027.11. Every Cosa Local entity class opts in."""
    import importlib
    import inspect

    from homeassistant.helpers import entity as entity_helper
    from homeassistant.helpers import entity_registry as er

    from custom_components.cosa_local.entity import CosaEntity

    classes = set()
    for platform in ('binary_sensor', 'button', 'climate', 'number', 'select', 'sensor', 'switch'):
        module = importlib.import_module(f'custom_components.cosa_local.{platform}')
        classes.update(
            cls
            for _name, cls in inspect.getmembers(module, inspect.isclass)
            if issubclass(cls, CosaEntity) and cls.__module__ == module.__name__
        )
    assert len(classes) >= 10
    requires_readd = entity_helper._entity_class_requires_readd
    assert [cls.__name__ for cls in classes if requires_readd(cls)] == []

    result = await hass.config_entries.flow.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'simulation'})
    assert result['type'] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = result['result']
    registry = er.async_get(hass)
    climate = next(
        item for item in er.async_entries_for_config_entry(registry, entry.entry_id) if item.domain == 'climate'
    )
    assert hass.states.get(climate.entity_id) is not None

    added = []
    original = CosaEntity.async_added_to_hass

    async def counting(self):
        added.append(self.entity_id)
        await original(self)

    monkeypatch.setattr(CosaEntity, 'async_added_to_hass', counting)
    registry.async_update_entity(climate.entity_id, new_entity_id='climate.renamed_cosa')
    await hass.async_block_till_done()
    assert hass.states.get(climate.entity_id) is None
    assert hass.states.get('climate.renamed_cosa') is not None
    assert added == []  # changed in place, not removed and added again

    entry.runtime_data.refresh()  # the runtime listener still writes the renamed entity
    await hass.async_block_till_done()
    assert hass.states.get('climate.renamed_cosa') is not None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_fresh_device_flow_needs_no_file_and_keeps_no_location(hass, monkeypatch, socket_enabled):
    """New or factory-reset device: identities are generated locally, nothing is read from /config."""
    import json
    import shutil

    port = free_port()
    import custom_components.cosa_local.device_store as ds

    original = ds.validate_profile

    def test_port(obj):
        obj['port'] = port if obj.get('port') == 8883 else obj['port']
        return original(obj)

    monkeypatch.setattr(ds, 'validate_profile', test_port)
    import custom_components.cosa_local.config_flow as cf

    monkeypatch.setattr(
        cf, '_private_ipv4', lambda v: '127.0.0.1' if v == '127.0.0.1' else (_ for _ in ()).throw(ValueError())
    )
    monkeypatch.setattr(
        cf, 'check_ports', lambda host, device=None: dict.fromkeys(('mqtt', 'dns_udp', 'dns_tcp', 'clock'), 'available')
    )
    hass.config.time_zone = 'Europe/Istanbul'
    seen = []
    for _ in range(2):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'fresh'})
        assert result['step_id'] == 'fresh'
        bad = await hass.config_entries.flow.async_configure(result['flow_id'], {'host': '8.8.8.8', 'device_ip': ''})
        assert bad['errors'] == {'host': 'invalid_address'}
        result = await hass.config_entries.flow.async_configure(
            result['flow_id'], {'host': '127.0.0.1', 'device_ip': ''}
        )
        assert result['type'] is FlowResultType.CREATE_ENTRY, result
        await hass.async_block_till_done()
        entry = hass.config_entries.async_entries(DOMAIN)[-1]
        profile = await hass.async_add_executor_job(entry.runtime_data.device_store.load)
        seen.append(profile['template'])
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    first, second = seen
    assert first['learn_node'] is True
    assert first['identity'] != second['identity']
    assert first['config']['endpoint']['timeZone'] == 'Europe/Istanbul'
    text = json.dumps(first).lower()
    assert 'latitude' not in text and 'longitude' not in text
    shutil.rmtree(hass.config.path('.storage'), ignore_errors=True)
