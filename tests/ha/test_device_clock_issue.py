"""The "thermostat clock is wrong" notice: readable and up to date."""

from types import SimpleNamespace

import pytest

pytest.importorskip('homeassistant')
from homeassistant.helpers import issue_registry as ir  # noqa: E402
from homeassistant.helpers.translation import async_get_translations  # noqa: E402
from custom_components.cosa_local import clock_health  # noqa: E402
from custom_components.cosa_local.const import DOMAIN  # noqa: E402
from tests.fakes import FakeRuntime  # noqa: E402


async def shown(hass, language):
    """Title and text as the Repairs page builds them."""
    issue = ir.async_get(hass).async_get_issue(DOMAIN, 'device_clock_clock')
    if issue is None:
        return None
    texts = await async_get_translations(hass, language, 'issues', [DOMAIN])
    base = f'component.{DOMAIN}.issues.{issue.translation_key}.'
    return [texts[base + part].format(**issue.translation_placeholders or {}) for part in ('title', 'description')]


async def test_drift_is_told_in_hours_and_minutes_and_follows_the_clock(hass, enable_custom_integrations):
    clock = ['boot', -3701]
    runtime = FakeRuntime(
        auto=object(),
        closed=False,
        device_clock=lambda: tuple(clock),
        controller=SimpleNamespace(session_alive=lambda: True),
    )
    tick, remove = clock_health.attach(hass, SimpleNamespace(entry_id='clock'), runtime)
    tick()
    title, text = await shown(hass, 'tr')
    assert title == 'Cosa cihazının saati 1 sa 2 dk geri'
    assert '3701' not in title + text
    clock[1] = 420
    tick()
    assert (await shown(hass, 'tr'))[0] == 'Cosa cihazının saati 0 sa 7 dk ileri'
    assert (await shown(hass, 'en'))[0] == 'The Cosa device clock is 0 h 7 min fast'
    clock[1] = 3
    tick()
    assert await shown(hass, 'tr') is None
    clock[1] = 900
    tick()
    remove()
    assert await shown(hass, 'tr') is None
