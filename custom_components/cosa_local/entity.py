"""Shared HA entity plumbing; only native HA entity controls."""
import logging

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.core import callback

from .const import DOMAIN
from .protocol_core.runtime import StaleState, UncertainWrite, Unavailable, describe

_LOGGER = logging.getLogger(__name__)


def _message_key(err):
    """Translation key that tells the user what happened to their request."""
    if isinstance(err, StaleState):
        return 'state_changed'
    if isinstance(err, UncertainWrite):
        return 'write_unconfirmed'
    if isinstance(err, Unavailable):
        return 'device_unavailable'
    return 'not_confirmed'


def invalid(key):
    """A request that cannot be meant: shown to the user, not logged as a fault."""
    return ServiceValidationError(translation_domain=DOMAIN, translation_key=key)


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
            # The title of a simulation is in the language of Home Assistant.
            name=entry.title if self.runtime.simulation else 'Cosa Local',
            # Shown in every language, so no words to translate.
            manufacturer='Cosa Local' if self.runtime.simulation else 'Cosa',
            model='V5 (demo)' if self.runtime.simulation else 'V5',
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
    def async_entity_id_changed(self, old_entity_id):
        # Nothing here is keyed on the entity id (the runtime listener is not),
        # so a renamed entity id is taken over in place instead of removing and
        # re-adding the entity. Each class that defines its own
        # async_added_to_hass must define this hook too (Home Assistant 2026.12).
        super().async_entity_id_changed(old_entity_id)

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
        except (OSError, ValueError, RuntimeError, TypeError) as err:
            _LOGGER.debug('Cosa Local %s not done (%s)', action, describe(err))
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=_message_key(err)) from None
