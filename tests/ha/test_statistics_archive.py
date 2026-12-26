"""Finished days are written once, into the file of their month."""

import json
from pathlib import Path
import time
from types import SimpleNamespace

import pytest

pytest.importorskip('homeassistant')
from homeassistant.helpers.storage import Store  # noqa: E402
from custom_components.cosa_local import async_remove_entry, statistics_archive, statistics_ha  # noqa: E402
from custom_components.cosa_local.statistics import SIZE  # noqa: E402
from tests.fakes import FakeRuntime  # noqa: E402

NOW = int(time.time() // 86400) * 86400 + 12 * 3600
DAYS = 400


@pytest.fixture
def home(hass, real_storage, monkeypatch):
    """A fake entry, with a clock that the test sets."""
    clock = SimpleNamespace(now=NOW)
    for module in (statistics_ha, statistics_archive):
        monkeypatch.setattr(module, 'time', lambda: clock.now)
    monkeypatch.setattr(statistics_ha, 'monotonic', lambda: clock.now - NOW + 1e6)
    entry = SimpleNamespace(entry_id='home', options={})
    snap = SimpleNamespace(target=22, mode='manual', option='home', open_window_state=False)

    async def start():
        runtime = FakeRuntime(simulation=False, closed=False, snapshot=lambda: snap, sensor=lambda _: 21)
        runtime.controller = SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'}))
        await statistics_ha.attach(hass, entry, runtime)
        return runtime

    async def save(runtime):
        """Two ticks a minute apart and the save that is due then."""
        statistics_ha.tick(runtime)
        clock.now += 60
        runtime.statistics_saved_at -= 1000
        statistics_ha.tick(runtime)
        await hass.async_block_till_done()
        await runtime.statistics_store.async_save(runtime.statistics.data(runtime.statistics_sealed))

    def files():
        return {path.name.removeprefix('cosa_local_stats.home').lstrip('.'): path for path in stored()}

    def stored():
        return sorted(Path(hass.config.path('.storage')).glob('cosa_local_stats.home*'))

    return SimpleNamespace(hass=hass, entry=entry, clock=clock, start=start, save=save, files=files)


async def fill(home):
    """All hours in the main file, none moved to a month's file yet."""
    hours = {str(NOW - NOW % 3600 - h * 3600): [3600, 60] + [1] * (SIZE - 2) for h in range(1, DAYS * 24)}
    data = {'version': 2, 'through': NOW - 60, 'hours': hours, 'warmups': []}
    await Store(home.hass, 1, 'cosa_local_stats.home', private=True).async_save(data)
    return hours


def held(path):
    return json.loads(path.read_text())['data']['hours']


async def test_finished_days_are_written_once(home):
    old = await fill(home)
    runtime = await home.start()
    assert len(runtime.statistics.hours) == len(old)
    await home.save(runtime)
    files = home.files()
    main = files.pop('')
    assert 24 <= len(held(main)) <= 49 and main.stat().st_size < 20_000
    kept = {hour for path in files.values() for hour in held(path)}
    assert not kept & set(held(main)) and kept | set(held(main)) >= set(old)

    written = {month: path.stat().st_ino for month, path in files.items()}  # an atomic write makes a new file
    for _ in range(5):
        await home.save(runtime)
    assert {month: path.stat().st_ino for month, path in home.files().items() if month} == written
    home.clock.now += 86400  # the next day: only the month that goes on
    await home.save(runtime)
    changed = [month for month, path in home.files().items() if month and path.stat().st_ino != written.get(month)]
    assert changed == [statistics_archive.month_of(statistics_archive.sealed_until(home.clock.now) - 1)]
    await statistics_ha.close(runtime)

    again = await home.start()
    assert set(again.statistics.hours) >= {int(hour) for hour in old}
    before = {month: path.stat().st_ino for month, path in home.files().items() if month}
    again.statistics_sealed = 0  # nothing known: compared, not written
    await home.save(again)
    assert {month: path.stat().st_ino for month, path in home.files().items() if month} == before
    await statistics_ha.close(again)


async def test_a_failed_write_loses_nothing(home, monkeypatch):
    old = await fill(home)
    runtime = await home.start()

    async def full(*_):
        raise OSError('disk full')

    monkeypatch.setattr(statistics_archive, 'save_verified', full)
    await home.save(runtime)
    assert set(held(home.files()[''])) >= set(old)
    assert runtime.statistics_sealed == 0 and not runtime.statistics_archiving
    await statistics_ha.close(runtime)


async def test_the_main_file_is_not_needed_to_find_the_months(home):
    old = await fill(home)
    runtime = await home.start()
    await home.save(runtime)
    await statistics_ha.close(runtime)
    recent = set(held(home.files()['']))
    home.files()[''].unlink()
    again = await home.start()
    found = again.statistics_boot or again.statistics.data()
    assert {hour for hour in old if hour not in recent} <= set(found['hours'])
    await statistics_ha.close(again)


async def test_a_shorter_retention_also_shortens_the_files(home):
    await fill(home)
    runtime = await home.start()
    await home.save(runtime)
    assert len(home.files()) > 12
    home.entry.options['history_days'] = 30
    await home.save(runtime)
    oldest = min(int(hour) for path in home.files().values() for hour in held(path))
    assert oldest >= home.clock.now - 30 * 86400 - 3600
    await statistics_ha.close(runtime)


async def test_deleting_and_removing_leave_no_file(home):
    await fill(home)
    runtime = await home.start()
    await home.save(runtime)
    await statistics_ha.clear(runtime)
    assert not home.files() and not runtime.statistics.hours
    await fill(home)
    runtime = await home.start()
    await home.save(runtime)
    await statistics_ha.close(runtime)
    assert len(home.files()) > 12
    await async_remove_entry(home.hass, SimpleNamespace(entry_id='home', data={}, options={}))
    assert not home.files()


async def test_a_damaged_month_does_not_hide_the_others(home):
    await fill(home)
    runtime = await home.start()
    await home.save(runtime)
    await statistics_ha.close(runtime)
    months = [month for month in home.files() if month]
    home.files()[months[3]].write_text('{')
    again = await home.start()
    found = {statistics_archive.month_of(hour) for hour in again.statistics.hours}
    assert again.statistics is not None and set(months) - {months[3]} <= found
    await statistics_ha.close(again)


async def test_a_damaged_row_costs_only_its_hour(home):
    """One hour of a month is no longer readable: the rest stays and the file is written without it."""
    await fill(home)
    runtime = await home.start()
    await home.save(runtime)
    await statistics_ha.close(runtime)
    month = [month for month in home.files() if month][3]
    path = home.files()[month]
    content = json.loads(path.read_text())
    hours = content['data']['hours']
    broken, whole = next(iter(hours)), len(hours)
    hours[broken] = [[1], 2]
    path.write_text(json.dumps(content))
    again = await home.start()
    assert int(broken) not in again.statistics.hours
    assert sum(statistics_archive.month_of(hour) == month for hour in again.statistics.hours) == whole - 1
    await home.save(again)
    assert broken not in held(home.files()[month]) and len(held(home.files()[month])) == whole - 1
    await statistics_ha.close(again)
