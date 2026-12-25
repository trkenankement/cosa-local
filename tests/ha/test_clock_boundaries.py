import pytest
from types import SimpleNamespace as NS
from homeassistant.helpers.storage import Store
from custom_components.cosa_local import statistics_archive, statistics_ha as s
from test_statistics_storage import review_runtime

pytestmark = pytest.mark.usefixtures('real_storage')
T = 1796601600
DAY = 86400


async def setup(hass, mp, now, full=False, extra=None):
    data = s.LocalStatistics(now=T)
    for key in ([-7 * DAY] if full else []) + [0] + (extra or []):
        for x in [0, 60]:
            data.observe(T + key + x, (20.0, 21.0, True, 'manual', 'home', False))
    await Store(hass, 1, 'cosa_local_stats.clock', private=True).async_save(data.data())
    r = review_runtime()
    wall = [T + now, 0]
    mp.setattr(s, 'time', lambda: wall[0])
    mp.setattr(s, 'monotonic', lambda: wall[1])
    await s.attach(hass, NS(entry_id='clock', options={'history_days': 7}), r)

    def tick(e, w):
        wall[:] = [T + w, e]
        s.tick(r)

    return r, tick


async def read(hass, r):
    """All that is on the disk: the main file with the finished months."""
    await s.close(r)
    data = await Store(hass, 1, 'cosa_local_stats.clock', private=True).async_load()
    archived, _ = await statistics_archive.load(hass, 'clock')
    return data and {**data, 'hours': {**archived, **data['hours']}}


@pytest.mark.parametrize(
    'boot,days,elapsed',
    [
        (True, 8, 299),
        (True, 8, 300),
        (True, 400, 301),
        (False, 8, 301),
        (False, 400, 301),
    ],
)
async def test_jump(hass, monkeypatch, boot, days, elapsed):
    r, tick = await setup(hass, monkeypatch, days * DAY if boot else 60)
    for t in [0, elapsed]:
        tick(t, t + days * DAY)
    saved = await read(hass, r)
    assert str(T) in saved['hours']


async def test_clear(hass, monkeypatch):
    r, tick = await setup(hass, monkeypatch, 8 * DAY)
    tick(1, 8 * DAY + 1)
    await s.clear(r)
    tick(400, 400)
    assert await read(hass, r) is None


async def test_sparse(hass, monkeypatch):
    r, tick = await setup(hass, monkeypatch, 0, extra=[2 * DAY])
    for t in [0, 300, 600, 660]:
        tick(t, t)
    saved = await read(hass, r)
    assert str(T + 2 * DAY) in saved['hours']


async def test_resume(hass, monkeypatch):
    r, tick = await setup(hass, monkeypatch, 0, full=True)
    for t in [0, 300, 360, 420]:
        tick(t, 3600 + t)
    saved = await read(hass, r)
    assert saved['through'] == T + 4020


async def test_late_clock(hass, monkeypatch):
    r, tick = await setup(hass, monkeypatch, 8 * DAY)
    for t in [0, 300, 360, 420]:
        tick(t, 8 * DAY + t)
    for t in range(500, 4101, 60):
        tick(t, t)
    saved = await read(hass, r)
    assert saved['through'] <= T + 4100


async def test_v1_clock_guard(hass, monkeypatch):
    row = [60.0, 60.0, 60.0, 0.0, 1200.0, 1200.0] + [0.0] * 15
    store = Store(hass, 1, 'cosa_local_stats.v1', private=True)
    await store.async_save({'version': 1, 'hours': {str(T): row}})
    elapsed = 0
    monkeypatch.setattr(s, 'monotonic', lambda: elapsed)
    monkeypatch.setattr(s, 'time', lambda: T + 400 * DAY + elapsed)
    runtime = review_runtime()
    await s.attach(hass, NS(entry_id='v1', options={'history_days': 7}), runtime)
    for elapsed in (0, 301, 361):
        s.tick(runtime)
    await s.close(runtime)
    assert str(T) in (await store.async_load())['hours']


@pytest.mark.parametrize('changed', [True, False])
async def test_repair_checks_current_clock(hass, monkeypatch, changed):
    from custom_components.cosa_local.repairs import async_create_fix_flow

    r, tick = await setup(hass, monkeypatch, 8 * DAY)
    entry = NS(runtime_data=r)
    original = hass.config_entries.async_get_entry
    monkeypatch.setattr(
        type(hass.config_entries), 'async_get_entry', lambda self, key: entry if key == 'clock' else original(key)
    )
    flow = await async_create_fix_flow(hass, 'statistics_clock_clock', {})
    flow.hass = hass
    assert (await flow.async_step_init())['step_id'] == 'confirm'
    tick(301, (9 if changed else 8) * DAY + 301)
    result = await flow.async_step_confirm({})
    assert result['type'] == ('abort' if changed else 'create_entry')
    assert (r.statistics_shadow is not None) == changed
    await s.close(r)


def clock_issue(hass):
    from homeassistant.helpers import issue_registry as ir

    return ir.async_get(hass).async_get_issue('cosa_local', 'statistics_clock_clock')


def steady(tick, gap, minutes, start=0):
    for minute in range(start, minutes + 1):
        tick(minute * 60, gap + minute * 60)


async def test_two_days_off_need_no_question(hass, monkeypatch):
    """A52: the clock was right, yet nothing was saved until somebody confirmed it."""
    r, tick = await setup(hass, monkeypatch, 2 * DAY)
    steady(tick, 2 * DAY, 14)
    assert clock_issue(hass) is None and r.statistics_shadow is not None
    assert (await Store(hass, 1, 'cosa_local_stats.clock', private=True).async_load())['through'] == T + 60
    steady(tick, 2 * DAY, 20, start=15)
    assert clock_issue(hass) is None and r.statistics_shadow is None
    saved = await read(hass, r)
    assert {str(T), str(T + 2 * DAY)} <= set(saved['hours'])
    assert saved['hours'][str(T + 2 * DAY)][1] >= 19 * 60  # the first minutes count as well


async def test_thermostat_clock_settles_a_long_gap_at_once(hass, monkeypatch):
    r, tick = await setup(hass, monkeypatch, 100 * DAY)
    assert clock_issue(hass) is not None  # too long to assume anything
    r.device_clock = lambda: ('boot', 40)
    steady(tick, 100 * DAY, 1)
    assert clock_issue(hass) is None and r.statistics_shadow is None
    await s.close(r)


@pytest.mark.parametrize('clock', [('boot', -2 * DAY), ('nuvia', 0), ('na', None)])
async def test_only_a_disagreeing_thermostat_makes_it_a_question(hass, monkeypatch, clock):
    # "nuvia" may be this Home Assistant itself answering the time request.
    r, tick = await setup(hass, monkeypatch, 2 * DAY)
    r.device_clock = lambda: clock
    steady(tick, 2 * DAY, 14)
    assert r.statistics_shadow is not None
    assert (clock_issue(hass) is not None) == (clock[0] == 'boot')
    steady(tick, 2 * DAY, 60, start=15)
    assert (r.statistics_shadow is not None) == (clock[0] == 'boot')
    await s.close(r)


async def test_a_clock_that_moves_after_the_start_is_a_question(hass, monkeypatch):
    r, tick = await setup(hass, monkeypatch, 2 * DAY)
    steady(tick, 2 * DAY, 5)
    steady(tick, 4 * DAY, 60, start=6)
    assert clock_issue(hass) is not None and r.statistics_shadow is not None
    assert str(T) in (await read(hass, r))['hours']


async def test_a_gap_longer_than_the_kept_history_is_a_question(hass, monkeypatch):
    # Accepting a wrong date here would delete everything that is stored.
    r, tick = await setup(hass, monkeypatch, 8 * DAY)
    steady(tick, 8 * DAY, 60)
    assert clock_issue(hass) is not None and r.statistics_shadow is not None
    await s.close(r)
