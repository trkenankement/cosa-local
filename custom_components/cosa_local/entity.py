"""Shared HA entity plumbing; only native HA entity controls."""

import logging

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.core import callback

from .const import DOMAIN
from .protocol_core import protocol as p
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


def _state_reason(snap):
    """Why the thermostat takes no setting in this state, or None."""
    if snap is None:
        return None
    if snap.open_window_state:
        return 'window_open'
    if snap.mode == 'ventilation' or snap.rollback or snap.rollback_at:
        return 'ventilation_running'
    return None if snap.mode in p.TESTED_MODES else 'preset_needed'


def invalid(key):
    """A refused request: shown to the user, not logged as a fault."""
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
            self._attr_translation_key = 'power_source' if key == 'powerSource' else key
        firmware, _thermostat, hardware = self.runtime.device_versions()
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            # Numbered when there are several; a simulation's is in Home Assistant's language.
            name=entry.title,
            # Shown in every language, so no words to translate.
            manufacturer='Cosa Local' if self.runtime.simulation else 'Cosa',
            model='V5 (demo)' if self.runtime.simulation else 'V5',
            sw_version=firmware,
            hw_version=hardware,
        )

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
        if not self.runtime.controller.writable:
            # Same reason the panel shows: the last write is not confirmed yet.
            raise invalid('review_required')
        try:
            return await self.runtime.execute(action, **parameters)
        except (OSError, ValueError, RuntimeError, TypeError) as err:
            _LOGGER.debug('Cosa Local %s not done (%s)', action, describe(err))
            if isinstance(err, Unavailable):
                raise invalid(_message_key(err)) from None
            if isinstance(err, ValueError) and (reason := _state_reason(self.snap)):
                raise invalid(reason) from None
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=_message_key(err)) from None
