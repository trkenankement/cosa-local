from homeassistant.components.button import ButtonEntity
from .entity import CosaEntity
from .protocol_core.protocol import can_start_ventilation, can_stop_ventilation

PARALLEL_UPDATES = 0  # the controller sends one command at a time


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([VentilationButton(entry, True), VentilationButton(entry, False)])


class VentilationButton(CosaEntity, ButtonEntity):
    def __init__(self, entry, start):
        self.start = start
        super().__init__(
            entry,
            'ventilation_start' if start else 'ventilation_stop',
            'Start ventilation' if start else 'Stop ventilation',
        )

    @property
    def available(self):
        s = self.snap
        if s is None or not self.runtime.controller.writable:
            return False
        if self.start:
            return can_start_ventilation(s)
        return can_stop_ventilation(s)

    async def async_press(self):
        await self.command('ventilation_on' if self.start else 'ventilation_off')
