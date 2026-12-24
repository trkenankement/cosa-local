"""Saving the weekly program: size, slow or lost answers, interference, recovery.

Every test ends with the same question: do Home Assistant's entities and the
panel data show what the thermostat really runs? The panel itself is not
clicked; the commands go through its WebSocket connection.
"""
from contextlib import suppress
from datetime import datetime, timedelta
import threading
import time

import pytest

from .harness import ApiError

OTHER_CODE = {'2': '4', '3': '2', '4': '2', '5': '2'}


# ---- helpers --------------------------------------------------------------

@pytest.fixture(scope='module')
def browser(ha):
    """One page for the whole module; it only carries the commands."""
    page = ha.open_browser()
    yield page
    page.close()


@pytest.fixture(autouse=True)
def healthy_device(ha, browser):
    """Each test starts and ends with a connected device without faults."""
    recover(ha, browser)
    ha.device.set_mode('schedule')
    wait_in_sync(ha, browser)
    yield
    recover(ha, browser)


def recover(ha, browser):
    device = ha.device
    device.reply_delay, device.on_command = 0.1, None
    device.drop_commands = device.drop_replies = False
    device.reconnect()
    ha.wait_device_ready()
    if view(ha, browser)['status']['pending_write']:
        device.disconnect()
        device.reconnect()
        ha.wait_device_ready()


def view(ha, browser):
    return browser.call_ws({'type': 'cosa_local/program/get', 'entry_id': ha.entry_id})


def start_draft(ha, browser):
    """Program and revision as the panel reads them before editing."""
    shown = view(ha, browser)
    return list(shown['rows']), shown.get('program_revision', shown['revision'])


def save(ha, browser, rows, revision):
    return browser.call_ws({'type': 'cosa_local/program/draft', 'entry_id': ha.entry_id,
                            'revision': revision, 'rows': rows})


def resync(ha, browser):
    return browser.call_ws({'type': 'cosa_local/resync', 'entry_id': ha.entry_id})


def error_code(browser, command):
    with pytest.raises(RuntimeError):
        command()
    return browser.calls[-1].answer['error']['code']


def running_slot(ha):
    now = ha.device.thermostat.now()
    return now.weekday() * 96 + now.hour * 4 + now.minute // 15


def change_slots(ha, rows, count):
    """Another profile in ``count`` slots, beginning with the running one."""
    week, first = list(''.join(rows)), running_slot(ha)
    for offset in range(count):
        slot = (first + offset) % len(week)
        week[slot] = OTHER_CODE[week[slot]]
    return [''.join(week[day * 96:day * 96 + 96]) for day in range(7)]


def differences(ha, browser):
    """What the panel and the climate entity show differently from the device."""
    device, shown = ha.device.thermostat, view(ha, browser)
    if not shown['available']:
        return {'available': False}
    control = device.control_fields()
    climate = ha.state(ha.climate_entity())['attributes']
    pairs = {'rows': (shown['rows'], device.program), 'mode': (shown['mode'], device.mode),
             'profiles': (shown['profiles'], device.profiles),
             'option': (shown['control']['option'], control['option']),
             'target': (shown['control']['target'], control['targetTemperature']),
             'climate temperature': (climate.get('temperature'), control['targetTemperature']),
             'climate preset': (climate.get('preset_mode'),
                                device.option if device.mode == 'manual' else 'schedule')}
    return {name: values for name, values in pairs.items() if values[0] != values[1]}


def wait_in_sync(ha, browser, timeout=5):
    with suppress(TimeoutError):
        ha.wait_until(lambda: not differences(ha, browser), timeout)
    assert differences(ha, browser) == {}


def wait_released(ha, browser, timeout=15):
    """Until no write is unconfirmed any more and the state is live again."""
    def released():
        shown = view(ha, browser)
        return shown['available'] and not shown['status']['pending_write']
    ha.wait_until(released, timeout, 'the write is still unconfirmed')


def during_save(ha, action, delay=0.5):
    """Run ``action`` in a thread shortly after the device received the program."""
    def start(updates):
        if 'schedule' in updates:
            threads.append(threading.Timer(delay, action))
            threads[-1].start()
    threads: list[threading.Timer] = []
    ha.device.on_command = start
    return threads


def program_commands(ha, first):
    return [command for command in ha.device.commands[first:] if 'schedule' in command.updates]


UNCONFIRMED = {'result': 'interrupted', 'confirmed': 0, 'pending': True}


def assert_unconfirmed(answer, requested, *, conflict=False):
    assert answer == {**UNCONFIRMED, 'requested': requested, 'conflict': conflict}


# ---- size and speed -------------------------------------------------------

SIZES = [1, 40, 480, 672]


# The answer time does not depend on the mode, so manual runs with one delay.
@pytest.mark.parametrize(('mode', 'slots', 'delay'), [
    *(('schedule', slots, delay) for slots in SIZES for delay in (0.1, 1, 3)),
    *(('manual', slots, 0.1) for slots in SIZES)])
def test_whole_program_in_one_command(ha, browser, mode, slots, delay):
    if mode == 'manual':
        ha.device.set_profile('sleep')
        wait_in_sync(ha, browser)
    ha.device.reply_delay = delay
    rows, revision = start_draft(ha, browser)
    wanted, sent = change_slots(ha, rows, slots), len(ha.device.commands)
    answer = save(ha, browser, wanted, revision)
    assert answer == {'result': 'confirmed', 'confirmed': slots, 'requested': slots,
                      'pending': False, 'conflict': False}
    assert ha.device.thermostat.program == wanted
    assert len(ha.device.commands) - sent == 1
    assert ha.device.thermostat.mode == mode
    wait_in_sync(ha, browser)


@pytest.mark.parametrize('new_day', ['3', '5'])  # Monday starts with the profile of Sunday night, or another one
@pytest.mark.parametrize('answer_delay', [0.1, 2])
def test_midnight_during_the_save(ha, browser, monkeypatch, answer_delay, new_day):
    """The thermostat changes to Monday's program row between the command and its answer."""
    device, thermostat = ha.device, ha.device.thermostat
    original = list(thermostat.program)
    clock = {'midnight': time.monotonic() + 3600}
    sunday = datetime(2026, 12, 20, 23, 59, 59, 999000)

    def now():
        left = clock['midnight'] - time.monotonic()
        return sunday if left > 0 else sunday + timedelta(seconds=1 - left)
    monkeypatch.setattr(thermostat, 'now', now)
    try:
        device.set_program(['2' * 96] * 6 + ['3' * 96])
        wait_in_sync(ha, browser)
        assert view(ha, browser)['control']['option'] == 'sleep'
        device.reply_delay = answer_delay
        rows, revision = start_draft(ha, browser)
        wanted, sent = [new_day * 96, *rows[1:6], '3' * 95 + '4'], len(device.commands)

        def strike(updates):
            clock['midnight'] = time.monotonic() + (0 if answer_delay < 1 else 0.7)
        device.on_command = strike
        answer = save(ha, browser, wanted, revision)
        assert (answer['result'], answer['pending'], answer['conflict']) == ('confirmed', False, False)
        assert thermostat.program == wanted and len(device.commands) - sent == 1
        wait_in_sync(ha, browser)
        assert view(ha, browser)['control']['option'] == {'3': 'sleep', '5': 'custom'}[new_day]
        # The next request is not refused because of the day that has passed.
        ha.call_service('climate', 'set_preset_mode', entity_id=ha.climate_entity(), preset_mode='home')
        assert (thermostat.mode, thermostat.option) == ('manual', 'home')
    finally:
        monkeypatch.undo()
        device.on_command = None
        device.set_program(original)


def test_unchanged_program_is_not_sent(ha, browser):
    rows, revision = start_draft(ha, browser)
    sent = len(ha.device.commands)
    assert save(ha, browser, rows, revision)['result'] == 'already_set'
    assert len(ha.device.commands) == sent


# ---- lost and late answers ------------------------------------------------

def test_lost_confirmation_is_settled_by_resync(ha, browser):
    rows, revision = start_draft(ha, browser)
    wanted = change_slots(ha, rows, 40)
    ha.device.drop_replies = True
    assert_unconfirmed(save(ha, browser, wanted, revision), 40)
    assert ha.device.thermostat.program == wanted
    ha.device.drop_replies = False
    # A report about something else proves nothing about the program.
    ha.device.set_heating(True)
    ha.device.set_heating(False)
    ha.device.set_heating(None)
    ha.device.set_mode('manual', 'away')
    shown = view(ha, browser)
    assert shown['status']['pending_write'] and not shown['editable']
    assert error_code(browser, lambda: save(ha, browser, rows, revision)) == 'cosa_unavailable'
    sent = len(ha.device.commands)
    assert resync(ha, browser) == {'result': 'reconnecting'}
    wait_released(ha, browser)
    wait_in_sync(ha, browser)
    assert ha.device.thermostat.program == wanted
    assert len(ha.device.commands) == sent  # nothing was sent again
    assert error_code(browser, lambda: resync(ha, browser)) == 'not_needed'


def test_lost_profile_confirmation_is_not_undone_by_resync(ha, browser):
    ha.device.set_profile('home')
    wait_in_sync(ha, browser)
    ha.device.drop_replies = True
    with pytest.raises(ApiError):
        ha.call_service('climate', 'set_preset_mode', entity_id=ha.climate_entity(), preset_mode='away')
    ha.device.drop_replies = False
    ha.device.set_heating(True)  # an unrelated report must not unlock the old state
    ha.device.set_heating(None)
    assert view(ha, browser)['status']['pending_write']
    resync(ha, browser)
    wait_released(ha, browser)
    # The startup settings must not carry the outdated profile to the device.
    startup = [message for message in ha.device.received if message.get('action') == 'config'][-1]['endpoint']
    assert startup.get('option', 'away') == 'away'
    assert startup.get('targetTemperature', 17.0) == 17.0
    wait_in_sync(ha, browser)
    assert ha.device.thermostat.option == 'away'


def test_lost_command_is_settled_by_resync(ha, browser):
    rows, revision = start_draft(ha, browser)
    ha.device.drop_commands = True
    assert_unconfirmed(save(ha, browser, change_slots(ha, rows, 40), revision), 40)
    ha.device.drop_commands = False
    resync(ha, browser)
    wait_released(ha, browser)
    wait_in_sync(ha, browser)
    assert ha.device.thermostat.program == rows


def test_late_answer_settles_itself(ha, browser):
    rows, revision = start_draft(ha, browser)
    wanted = change_slots(ha, rows, 40)
    ha.device.reply_delay = 10
    assert_unconfirmed(save(ha, browser, wanted, revision), 40)
    wait_released(ha, browser)
    wait_in_sync(ha, browser)
    assert ha.device.thermostat.program == wanted


@pytest.mark.parametrize('applied', [False, True])
def test_connection_lost_during_save(ha, browser, applied):
    rows, revision = start_draft(ha, browser)
    wanted = change_slots(ha, rows, 480)
    ha.device.reply_delay, ha.device.drop_replies = (0.1, True) if applied else (3, False)
    during_save(ha, ha.device.disconnect)
    assert_unconfirmed(save(ha, browser, wanted, revision), 480)
    ha.device.reconnect()
    wait_released(ha, browser)
    wait_in_sync(ha, browser)
    assert ha.device.thermostat.program == (wanted if applied else rows)


# ---- somebody else changes something --------------------------------------

@pytest.mark.parametrize('command_lost', [False, True])
def test_edit_at_the_thermostat_during_save(ha, browser, command_lost):
    rows, revision = start_draft(ha, browser)
    wanted = change_slots(ha, rows, 20)
    edited = [*rows[:6], '5' * 96]
    ha.device.reply_delay = 1.5
    if command_lost:
        def lose(updates):
            threading.Timer(0.5, ha.device.set_program, [edited]).start()
            return False
        ha.device.on_command = lose
    else:
        during_save(ha, lambda: ha.device.set_program(edited))
    answer = save(ha, browser, wanted, revision)
    if command_lost:
        assert_unconfirmed(answer, 20, conflict=True)
        resync(ha, browser)
        wait_released(ha, browser)
    else:
        assert answer == {'result': 'confirmed', 'confirmed': 20, 'requested': 20,
                          'pending': False, 'conflict': True}
    assert ha.device.thermostat.program == (edited if command_lost else wanted)
    wait_in_sync(ha, browser)


def test_draft_survives_changes_that_are_not_the_program(ha, browser):
    rows, revision = start_draft(ha, browser)
    ha.device.set_profile('away')
    ha.device.set_temperature('sleep', 18.5)
    ha.device.disconnect()
    ha.device.reconnect()
    ha.wait_device_ready()
    wanted = change_slots(ha, rows, 3)
    assert save(ha, browser, wanted, revision)['result'] == 'confirmed'
    ha.device.set_temperature('sleep', 19.0)
    wait_in_sync(ha, browser)
    # The program itself changed: this draft is outdated and is not sent.
    sent = len(ha.device.commands)
    assert error_code(browser, lambda: save(ha, browser, rows, revision)) == 'stale'
    assert len(ha.device.commands) == sent


def test_service_call_during_save_is_carried_out(ha, browser):
    rows, revision = start_draft(ha, browser)
    failures = []

    def hold_sleep():
        try:
            ha.call_service('climate', 'set_preset_mode', entity_id=ha.climate_entity(), preset_mode='sleep')
        except ApiError as error:
            failures.append(error)
    ha.device.reply_delay = 2
    threads = during_save(ha, hold_sleep)
    wanted = change_slots(ha, rows, 40)
    assert save(ha, browser, wanted, revision)['result'] == 'confirmed'
    threads[0].join(15)
    assert failures == []
    assert (ha.device.thermostat.mode, ha.device.thermostat.option) == ('manual', 'sleep')
    assert ha.device.thermostat.program == wanted
    wait_in_sync(ha, browser)


def test_service_call_is_refused_after_a_change_at_the_thermostat(ha, browser):
    rows, revision = start_draft(ha, browser)
    failures = []

    def interfere():
        waiting = threading.Thread(target=call)
        waiting.start()
        threading.Timer(0.5, ha.device.set_profile, ['away']).start()
        waiting.join(15)

    def call():
        try:
            ha.call_service('climate', 'set_preset_mode', entity_id=ha.climate_entity(), preset_mode='sleep')
        except ApiError as error:
            failures.append(error)
    ha.device.reply_delay = 2
    threads = during_save(ha, interfere)
    assert save(ha, browser, change_slots(ha, rows, 40), revision)['result'] == 'confirmed'
    threads[0].join(15)
    assert len(failures) == 1
    assert (ha.device.thermostat.mode, ha.device.thermostat.option) == ('manual', 'away')
    wait_in_sync(ha, browser)


# ---- target temperature while the program uses Custom ----------------------

def test_target_with_custom_in_the_program(ha, browser):
    rows, _ = start_draft(ha, browser)
    ha.device.set_program([*rows[:6], '5' * 96])
    wait_in_sync(ha, browser)
    active = ha.device.thermostat.control_fields()['option']
    before = dict(ha.device.thermostat.profiles)
    try:
        assert view(ha, browser)['control']['target_profile'] == active
        ha.call_service('climate', 'set_temperature', entity_id=ha.climate_entity(), temperature=20.5)
        assert ha.device.thermostat.profiles == {**before, active: 20.5}
        assert ha.device.thermostat.mode == 'schedule'
        wait_in_sync(ha, browser)
    finally:
        ha.device.set_program(rows)
        ha.device.set_temperature(active, before[active])
