"""Heating-only climate control. No off/cooling command is invented."""
from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode, HVACAction
from homeassistant.const import UnitOfTemperature, ATTR_TEMPERATURE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.temperature import display_temp
from .entity import CosaEntity
from .protocol_core import protocol as p

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([CosaClimate(entry)])

class CosaClimate(CosaEntity, ClimateEntity):
    # native_* temperature properties (Home Assistant 2026.11+, the old names
    # stop working in 2027.11); the minimum supported release is 2026.12.
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.HEAT]
    _attr_min_temp = p.MIN_TEMP
    _attr_max_temp = p.MAX_TEMP
    _attr_target_temperature_step = p.TEMP_STEP

    def __init__(self, entry):
        super().__init__(entry, 'climate', None)
        # Name stays the device name; the key only translates preset names.
        self._attr_translation_key = 'thermostat'

    @property
    def supported_features(self):
        snap = self.snap
        controller = self.runtime.controller
        return (ClimateEntityFeature.PRESET_MODE | ClimateEntityFeature.TARGET_TEMPERATURE
                if snap is not None and controller.writable and p.can_adjust_manual_target(snap)
                else ClimateEntityFeature.PRESET_MODE)

    @property
    def extra_state_attributes(self):
        # Keep the current target readable even when HA must not show edit controls.
        snap = self.snap
        if snap is not None and not self.supported_features & ClimateEntityFeature.TARGET_TEMPERATURE:
            return {ATTR_TEMPERATURE: display_temp(self.hass, snap.target, UnitOfTemperature.CELSIUS, self.precision)}
        return None

    @property
    def hvac_mode(self):
        return HVACMode.HEAT if self.snap else None

    @property
    def hvac_action(self):
        if self.snap is None:
            return None
        return HVACAction.HEATING if self.runtime.controller.live.health.get('combiState') == 'on' else HVACAction.IDLE

    def _current(self):
        return self.runtime.sensor('temperature')

    @property
    def current_humidity(self):
        return self.runtime.sensor('humidity')

    def _target(self):
        return self.snap.target if self.snap else None

    native_current_temperature = property(_current)
    native_target_temperature = property(_target)

    @property
    def preset_modes(self):
        # Ventilation is shown while it runs; it is started with its own button.
        running = ['ventilation'] if self.preset_mode == 'ventilation' else []
        return [*p.PROFILES, 'schedule', *running]

    @property
    def preset_mode(self):
        snap = self.snap
        if snap is None:
            return None
        if snap.mode == 'manual':
            return snap.option
        return snap.mode if snap.mode in ('schedule', 'ventilation') else None

    async def async_set_hvac_mode(self, hvac_mode):
        if hvac_mode != HVACMode.HEAT or self.snap is None:
            raise HomeAssistantError('Only confirmed heating operation is supported')
        # Already heating configuration; no actuator write.

    async def async_set_temperature(self, **kwargs):
        # HA may pass extra keys (e.g. hvac_mode); only heating is supported.
        mode = kwargs.get('hvac_mode')
        if ATTR_TEMPERATURE not in kwargs or self.snap is None or (mode is not None and mode != HVACMode.HEAT):
            raise HomeAssistantError('A target temperature in heating mode is required')
        await self.command('manual_target', value=kwargs[ATTR_TEMPERATURE])

    async def async_set_preset_mode(self, preset_mode):
        if preset_mode == 'schedule':
            await self.command('schedule')
        elif preset_mode in p.PROFILES:
            await self.command('manual', profile=preset_mode)
        elif preset_mode == 'ventilation':
            return  # offered only while it already runs
        else:
            raise HomeAssistantError('Unsupported preset')
