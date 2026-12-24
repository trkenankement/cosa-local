from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import RestoreEntity
from .const import DOMAIN
from .entity import CosaEntity, invalid
from .protocol_core import protocol as p

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([DurationSelect(entry)]
                       + ([] if entry.runtime_data.simulation else [BoilerModeSelect(entry)]))

class DurationSelect(CosaEntity, SelectEntity):
    _attr_options = [str(x) for x in p.DURATIONS]

    def __init__(self, entry):
        super().__init__(entry, 'duration', 'Ventilation duration (min)')

    @property
    def current_option(self):
        return str(self.snap.open_window_duration) if self.snap else None

    async def async_select_option(self, option):
        if option not in self.options:
            raise invalid('unknown_choice')
        await self.command('window_duration', minutes=int(option))


BOILER_MODES = ('follow', 'fixed')


class BoilerModeSelect(CosaEntity, SelectEntity, RestoreEntity):
    """"Petek suyu ayarı": follow the recommendation, or keep the boiler fixed.

    Fixed: the user keeps the boiler on their own value on purpose. Curve
    advice is then informational only; a warning appears only when the room
    measurably does not get warm enough. Stored in HA, nothing is sent.
    """
    _attr_options = list(BOILER_MODES)
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry):
        super().__init__(entry, 'boiler_mode', 'Boiler water setting')

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        advisor = getattr(self.runtime, 'flow_advisor', None)
        if getattr(advisor, 'has_stored_mode', False):
            return
        if last is not None and last.state in BOILER_MODES:
            self.runtime.boiler_mode = last.state

    @callback
    def async_entity_id_changed(self, old_entity_id):
        # The restored value is not keyed on the entity id: change it in place.
        super().async_entity_id_changed(old_entity_id)

    @property
    def available(self):
        return not self.runtime.closed

    @property
    def current_option(self):
        return getattr(self.runtime, 'boiler_mode', 'follow')

    async def async_select_option(self, option):
        if option not in BOILER_MODES:
            raise invalid('unknown_choice')
        advisor = getattr(self.runtime, 'flow_advisor', None)
        if advisor is not None:
            try:
                await advisor.confirm_mode(option)
            except Exception as err:
                self.async_write_ha_state()
                self.runtime.refresh()
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key='choice_not_saved') from err
        self.runtime.boiler_mode = option
        self.async_write_ha_state()
        advisor = getattr(self.runtime, 'flow_advisor', None)
        if advisor is not None:
            await advisor.tick(write=False)   # the panel sees the new advice at once
        self.runtime.refresh()
