"""Four profile temperatures within validated device write bounds, and the
boiler flow temperature the user set by hand (stored in HA, never sent)."""
from homeassistant.components.number import NumberEntity, NumberDeviceClass, NumberMode, RestoreNumber
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import callback
from .entity import CosaEntity
from .protocol_core import protocol as p

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ProfileNumber(entry, profile) for profile in p.PROFILES]
                       + ([] if entry.runtime_data.simulation else [BoilerSetNumber(entry)]))

class ProfileNumber(CosaEntity, NumberEntity):
    _attr_native_min_value = p.MIN_TEMP
    _attr_native_max_value = p.MAX_TEMP
    _attr_native_step = p.TEMP_STEP
    _attr_mode = NumberMode.BOX
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, entry, profile):
        super().__init__(entry, f'profile_{profile}', f'{profile.capitalize()} temperature')
        self.profile = profile

    @property
    def native_value(self):
        return self.snap.profiles[self.profile] if self.snap else None

    async def async_set_native_value(self, value):
        await self.command('temperature', profile=self.profile, value=value)


class BoilerSetNumber(CosaEntity, RestoreNumber):
    """"Kombide ayarlı petek suyu": the set value on the boiler's own panel.

    Entered by the user after changing the boiler. Nothing is written to any
    device; the flow advisor uses it to learn the curve on relay-only boilers
    and to say when the boiler should be set differently.
    """
    _attr_native_min_value = 30
    _attr_native_max_value = 80
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry):
        super().__init__(entry, 'boiler_flow_setpoint', 'Boiler set flow temperature')

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        value = None if last is None else last.native_value
        if isinstance(value, (int, float)) and 30 <= value <= 80:
            self.runtime.boiler_set = float(value)

    @callback
    def async_entity_id_changed(self, old_entity_id):
        # The restored value is not keyed on the entity id: change it in place.
        super().async_entity_id_changed(old_entity_id)

    @property
    def available(self):
        return not self.runtime.closed

    @property
    def native_value(self):
        return getattr(self.runtime, 'boiler_set', None)

    async def async_set_native_value(self, value):
        self.runtime.boiler_set = float(value)
        self.async_write_ha_state()
        advisor = getattr(self.runtime, 'flow_advisor', None)
        if advisor is not None:
            await advisor.tick(write=False)   # the panel sees the new advice at once
        self.runtime.refresh()
