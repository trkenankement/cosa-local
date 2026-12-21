"""Repair flows: the Repairs dialog can delete a leftover startup file."""
from __future__ import annotations

import probatio as vol

from homeassistant.components.repairs import ConfirmRepairFlow, RepairsFlow
from homeassistant.core import HomeAssistant

from .bootstrap_file import delete_leftover_bootstrap, leftover_bootstrap
from .const import DEFAULT_BOOTSTRAP

BOOTSTRAP_PREFIX = 'bootstrap_file_'


class BootstrapFileFlow(RepairsFlow):
    """Confirm, then delete the startup file from the config folder.

    Cosa Local already keeps its own private copy, so nothing it needs is
    lost. Only the file names the entry was set up with are touched.
    """

    def __init__(self, entry_id: str) -> None:
        self._entry_id = entry_id

    async def async_step_init(self, user_input=None):
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None):
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        if entry is None:
            return self.async_abort(reason='entry_missing')
        config_dir = self.hass.config.config_dir
        names = (entry.data.get('bootstrap'), DEFAULT_BOOTSTRAP)
        errors = {}
        if user_input is not None:
            try:
                await self.hass.async_add_executor_job(delete_leftover_bootstrap, config_dir, names)
                left = await self.hass.async_add_executor_job(leftover_bootstrap, config_dir, names)
            except OSError:
                left = ...
            if left is None:
                # Let the periodic check see the folder is clean; a file put back
                # later then raises the issue again.
                check = getattr(getattr(entry, 'runtime_data', None), 'bootstrap_issue_check', None)
                if check is not None:
                    await check()
                return self.async_create_entry(data={})
            errors['base'] = 'delete_failed'
        try:
            found = await self.hass.async_add_executor_job(leftover_bootstrap, config_dir, names)
        except OSError:
            found = None
        return self.async_show_form(step_id='confirm', data_schema=vol.Schema({}), errors=errors,
                                    description_placeholders={'file': found or DEFAULT_BOOTSTRAP})


class StatisticsClockFlow(RepairsFlow):
    def __init__(self, entry_id):
        self.entry_id = entry_id

    async def async_step_init(self, user_input=None):
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None):
        from homeassistant.util import dt as dt_util
        from .statistics_ha import confirm_clock
        entry = self.hass.config_entries.async_get_entry(self.entry_id)
        runtime = getattr(entry, 'runtime_data', None)
        if getattr(runtime, 'statistics_shadow', None) is None:
            return self.async_abort(reason='changed')
        if user_input is not None:
            if runtime is not self._runtime or not confirm_clock(runtime, self.offset):
                return self.async_abort(reason='changed')
            return self.async_create_entry(data={})
        self._runtime = runtime
        self.offset = runtime.shadow_offset
        return self.async_show_form(step_id='confirm', data_schema=vol.Schema({}),
                                    description_placeholders={'date': dt_util.now().isoformat(timespec='minutes')})


class StorePermissionsFlow(RepairsFlow):
    """Confirm, then give the entry's private store the HA user and owner-only modes.

    Only tightens owner and mode (see private.repair_entry_permissions); the
    contents are not touched. The entry is reloaded afterwards.
    """

    def __init__(self, entry_id: str) -> None:
        self._entry_id = entry_id

    async def async_step_init(self, user_input=None):
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None):
        from .private import repair_entry_permissions
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        if entry is None or not entry.data.get('storage'):
            return self.async_abort(reason='entry_missing')
        errors = {}
        if user_input is not None:
            try:
                await self.hass.async_add_executor_job(repair_entry_permissions, self.hass.config.config_dir,
                                                       entry.data['storage'])
            except (OSError, ValueError):
                errors['base'] = 'repair_failed'
            else:
                self.hass.config_entries.async_schedule_reload(self._entry_id)
                return self.async_create_entry(data={})
        return self.async_show_form(step_id='confirm', data_schema=vol.Schema({}), errors=errors)


async def async_create_fix_flow(hass: HomeAssistant, issue_id: str, data) -> RepairsFlow:
    if issue_id.startswith('statistics_clock_'):
        return StatisticsClockFlow(issue_id.removeprefix('statistics_clock_'))
    if issue_id.startswith('store_permissions_'):
        return StorePermissionsFlow((data or {}).get('entry_id') or issue_id.removeprefix('store_permissions_'))
    if issue_id.startswith(BOOTSTRAP_PREFIX):
        entry_id = (data or {}).get('entry_id') or issue_id[len(BOOTSTRAP_PREFIX):]
        return BootstrapFileFlow(entry_id)
    return ConfirmRepairFlow()
