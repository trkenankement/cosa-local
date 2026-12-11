"""Home Assistant lifecycle for Cosa Local."""
from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from .const import DOMAIN, PLATFORMS

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant


try:  # the pure protocol/flow modules are also imported without HA (tests, tools)
    from homeassistant.helpers import config_validation as cv
except ImportError:  # pragma: no cover
    cv = None
if cv is not None:
    # Set up from the UI only; no YAML configuration.
    CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass, config):
    # panel.py reads manifest.json at import: import it off the event loop.
    import importlib
    panel = await hass.async_add_executor_job(importlib.import_module, f'{__name__}.panel')
    await panel.setup(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from homeassistant.core import callback
    from homeassistant.exceptions import ConfigEntryNotReady
    from homeassistant.helpers.event import async_track_time_interval
    from .ha_runtime import create_runtime

    try:
        runtime = await create_runtime(hass.config.config_dir, entry.data, hass.async_add_executor_job)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError):
        raise ConfigEntryNotReady('Cosa Local configuration or local listener unavailable; check private configuration') from None
    entry.runtime_data = runtime
    runtime.create_task = lambda coro, name: entry.async_create_task(hass, coro, name)
    from . import statistics_ha
    # Everything after the listeners are bound runs under one cleanup, so a
    # failed setup never leaves 8883/53/80 bound for HA's retry.
    platforms_loaded = False
    try:
        await statistics_ha.attach(hass, entry, runtime)
        if getattr(runtime, 'auto', None) is not None and hasattr(runtime.backend, 'outdoor_temperature'):
            runtime.backend.outdoor_temperature = lambda: outdoor_temperature(hass, entry)
        from . import clock_health
        clock_tick, runtime.clock_issue_remove = clock_health.attach(hass, entry, runtime)
        runtime.service_issue_remove = service_issue(hass, entry, runtime)

        @callback
        def update_entities(now):
            runtime.refresh(now)
            statistics_ha.tick(runtime)
            clock_tick()

        from . import flow_ha
        advisor = runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)

        async def flow_tick(now):
            await advisor.tick()

        control = None
        if getattr(runtime, 'auto', None) is not None:
            from .local_control import LocalControl
            control = LocalControl(runtime, entry)
            runtime.local_control = control

        async def control_tick(now):
            from homeassistant.util import dt as dt_util
            if control is not None and control.active:
                await control.tick(dt_util.now())

        runtime.remove_tick = async_track_time_interval(hass, update_entities, timedelta(seconds=1))
        if control is not None:
            runtime.remove_control_tick = async_track_time_interval(hass, control_tick, timedelta(seconds=20))
        if advisor is not None:
            runtime.remove_flow_tick = async_track_time_interval(hass, flow_tick, timedelta(seconds=60))
        await hass.config_entries.async_forward_entry_setups(entry, list(PLATFORMS))
        platforms_loaded = True
        from .panel import add_entry
        await add_entry(hass, entry)

        # HA stop does not unload entries: save statistics and device state now.
        from homeassistant.const import EVENT_HOMEASSISTANT_STOP

        stop_listener = None

        async def _on_stop(_event):
            nonlocal stop_listener
            stop_listener = None  # a fired once-listener must not be removed again
            try:
                await statistics_ha.close(runtime)
            finally:
                await runtime.close()

        stop_listener = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _on_stop)

        @callback
        def _remove_stop_listener():
            if stop_listener is not None:
                stop_listener()

        entry.async_on_unload(_remove_stop_listener)
    except BaseException:
        try:
            if platforms_loaded:
                await hass.config_entries.async_unload_platforms(entry, list(PLATFORMS))
        finally:
            _remove_issues(runtime)
            await runtime.close()
        raise
    return True


def _remove_issues(runtime):
    for name in ('clock_issue_remove', 'service_issue_remove'):
        remove = getattr(runtime, name, None)
        if remove is not None:
            remove()


def service_issue(hass, entry, runtime):
    """Repairs issue when an enabled DNS/clock helper could not bind its port.

    MQTT keeps running; without the helper the device cannot resolve or get
    its clock from HA. Returns the remover (None when no helper is enabled).
    """
    services = getattr(runtime, 'services', None)
    if services is None:
        return None
    from homeassistant.helpers import issue_registry as ir
    status = services.status
    failed = [name for name in ('dns', 'clock') if status.get(f'{name}_error')]
    issue_id = 'service_port_' + entry.entry_id
    if not failed:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return None
    ports = ', '.join({'dns': 'DNS 53', 'clock': 'HTTP 80'}[name] for name in failed)
    ir.async_create_issue(hass, DOMAIN, issue_id, is_fixable=False, severity=ir.IssueSeverity.WARNING,
                          translation_key='service_port_busy', translation_placeholders={'ports': ports})
    return lambda: ir.async_delete_issue(hass, DOMAIN, issue_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, list(PLATFORMS)):
        return False
    from .panel import remove_entry
    from . import statistics_ha
    try:
        await remove_entry(hass, entry)
        _remove_issues(entry.runtime_data)
    finally:
        # Same order as the stop handler: statistics first, then the runtime.
        try:
            await statistics_ha.close(entry.runtime_data)
        finally:
            await entry.runtime_data.close()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Entry deleted (after unload): drop its stores and private directory.

    Failures are logged only; HA has already removed the entry.
    """
    import logging
    from homeassistant.helpers.storage import Store
    log = logging.getLogger(__name__)
    for key in ('cosa_local_flow', 'cosa_local_stats'):
        try:
            await Store(hass, 1, f'{key}.{entry.entry_id}', private=True).async_remove()
        except Exception:
            log.warning('Cosa Local: %s storage not removed', key)
    token = entry.data.get('storage')
    if token:
        from .private import remove_entry_directory
        try:
            await hass.async_add_executor_job(remove_entry_directory, hass.config.config_dir, token)
        except Exception:
            log.warning('Cosa Local: private entry directory not removed; delete it under .storage/cosa_local by hand')


def outdoor_temperature(hass, entry):
    """Outdoor temperature in C from HA (option ``outdoor_entity`` or the first weather entity)."""
    from homeassistant.const import UnitOfTemperature
    from homeassistant.util.unit_conversion import TemperatureConverter
    wanted = entry.options.get('outdoor_entity')
    states = [hass.states.get(wanted)] if wanted else hass.states.async_all('weather')
    for state in states:
        if state is None:
            continue
        if state.domain == 'weather':
            value = state.attributes.get('temperature')
            unit = state.attributes.get('temperature_unit') or hass.config.units.temperature_unit
        else:
            value = state.state
            unit = state.attributes.get('unit_of_measurement') or UnitOfTemperature.CELSIUS
        try:
            value = float(value)
        except (TypeError, ValueError):
            continue
        if unit != UnitOfTemperature.CELSIUS:
            value = TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)
        return value
    return None
