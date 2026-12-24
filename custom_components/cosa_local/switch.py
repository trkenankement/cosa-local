from homeassistant.components.switch import SwitchEntity
from .entity import CosaEntity

PARALLEL_UPDATES = 0  # the controller sends one command at a time


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([WindowDetection(entry)])


class WindowDetection(CosaEntity, SwitchEntity):
    def __init__(self, entry):
        super().__init__(entry, 'window_detection', 'Automatic window detection')

    @property
    def is_on(self):
        return self.snap.open_window_enabled if self.snap else None

    async def async_turn_on(self, **kwargs):
        await self.command('window_detection', enabled=True)

    async def async_turn_off(self, **kwargs):
        await self.command('window_detection', enabled=False)
