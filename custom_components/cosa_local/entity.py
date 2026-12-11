"""Shared HA entity plumbing; only native HA entity controls."""
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.core import callback

from .const import DOMAIN


class CosaEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry, key, name):
        self.runtime = entry.runtime_data
        self._attr_unique_id = f'{entry.entry_id}_{key}'
        if name is None:
            self._attr_name = None
        else:
            self._attr_translation_key = "power_source" if key == "powerSource" else key
        versions = getattr(self.runtime, 'device_versions', None)
        firmware, _thermostat, hardware = versions() if versions is not None else (None, None, None)
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)},
            name='Cosa Local (Simulation)' if self.runtime.simulation else 'Cosa Local',
            manufacturer='Simulation' if self.runtime.simulation else 'Cosa',
            model='Synthetic V5' if self.runtime.simulation else 'V5 Heating (local)',
            sw_version=firmware, hw_version=hardware)

    @property
    def snap(self):
        return self.runtime.snapshot()

    @property
    def available(self):
        return self.snap is not None

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.runtime.add_listener(self._refresh))

    @callback
    def _refresh(self):
        self.async_write_ha_state()

    async def command(self, action, **parameters):
        controller = getattr(self.runtime, 'controller', None)
        if controller is not None and not controller.writable:
            # Same reason the panel shows: the last write is not confirmed yet.
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key='review_required')
        try:
            return await self.runtime.execute(action, **parameters)
        except (OSError, ValueError, RuntimeError, TypeError):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key='not_confirmed') from None
