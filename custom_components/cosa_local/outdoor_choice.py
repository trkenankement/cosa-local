"""Choosing the outdoor temperature source: any suitable entity but Cosa's own.

The room temperature that Cosa reports was offered as well. Taken as the
weather it makes every recommendation wrong, so it is neither offered nor
accepted. An older choice stays in the options; the owner is told about it.
"""

from __future__ import annotations

import math
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry, issue_registry, selector

from . import outdoor
from .const import DOMAIN

OPTION = 'outdoor_entity'
UNKNOWN = '–'  # the same in every language


class EntityPicker(selector.EntitySelector):
    """Hides ``exclude_entities`` in the dialog but lets them pass the schema.

    The schema would refuse one in English; the dialog's own check says why.
    """

    def __call__(self, data: Any) -> str | list[str]:
        allowed = {key: value for key, value in self.config.items() if key != 'exclude_entities'}
        return selector.EntitySelector(allowed)(data)


def own_entities(hass: HomeAssistant, domain: str | None = None) -> list[str]:
    """Entities of this integration, of all its entries."""
    return [
        entity.entity_id
        for entity in entity_registry.async_get(hass).entities.values()
        if entity.platform == DOMAIN and domain in (None, entity.domain)
    ]


def picker(hass: HomeAssistant) -> EntityPicker:
    """A temperature sensor or a weather entity, for example Met.no."""
    return EntityPicker(
        selector.EntitySelectorConfig(
            filter=[
                selector.EntityFilterSelectorConfig(domain='sensor', device_class='temperature'),
                selector.EntityFilterSelectorConfig(domain='weather'),
            ],
            exclude_entities=own_entities(hass),
        )
    )


def errors(hass: HomeAssistant, chosen: str | None) -> dict[str, str]:
    """Form error when the choice is a value of Cosa Local itself."""
    return {OPTION: 'own_outdoor_source'} if chosen and chosen in own_entities(hass) else {}


def in_use(hass: HomeAssistant, wanted: str | None) -> str:
    """Name and value of the source in use, chosen or automatic.

    Whole degrees: the dialog does not know whether its reader writes 6.5 or 6,5.
    """
    state = outdoor.pick_source(wanted, hass.states.get, [] if wanted else hass.states.async_all('weather'))
    if state is None:
        return UNKNOWN
    value = outdoor.read_state(
        state.domain,
        state.state,
        state.attributes,
        default_unit=outdoor.CELSIUS,
        ha_unit=hass.config.units.temperature_unit,
    )
    return f'{state.name} ({UNKNOWN if value is None else math.floor(value + 0.5)} °C)'


def watch(hass: HomeAssistant, entry) -> None:
    """Repairs notice while an older choice of Cosa's own value is stored."""
    issue_id = 'outdoor_own_' + entry.entry_id

    @callback
    def remove() -> None:
        issue_registry.async_delete_issue(hass, DOMAIN, issue_id)

    async def check(_hass=None, _entry=None) -> None:
        if not errors(hass, entry.options.get(OPTION)):
            remove()
            return
        issue_registry.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=issue_registry.IssueSeverity.WARNING,
            translation_key='outdoor_own_source',
        )

    entry.async_on_unload(entry.add_update_listener(check))
    entry.async_on_unload(remove)
    entry.async_create_task(hass, check())
