"""The "Heating water temperature" form: what is asked, its limits and its checks.

The form is divided into a daily part and a folded one. Entry options stay one
flat ``flow_*`` list, as versions before 1.2.0 stored them.
"""
from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from . import flow

ADVANCED = 'flow_advanced'
OUTPUT = 'flow_output_entity'
MODULATION = 'flow_modulation_entity'

# field: (lowest, highest, step, unit). The dialog itself has no limits: it
# would answer a wrong number in English and without naming the range.
RANGES = {
    'flow_min_flow': (20, 60, 1, '°C'),
    'flow_max_flow': (30, 80, 1, '°C'),
    'flow_design_outdoor': (-30, 15, 1, '°C'),
    'flow_design_flow': (30, 80, 1, '°C'),
    'flow_design_return': (20, 70, 1, '°C'),
    'flow_slope': (0.1, 3.5, 0.1, None),
    'flow_level': (-15, 15, 0.5, '°C'),
    'flow_room_gain': (0, 6, 0.5, '°C'),
    'flow_gains': (0, 8, 0.5, '°C'),
}


def _number(field: str) -> selector.NumberSelector:
    _low, _high, step, unit = RANGES[field]
    config = selector.NumberSelectorConfig(mode=selector.NumberSelectorMode.BOX, step=step)
    if unit:
        config['unit_of_measurement'] = unit
    return selector.NumberSelector(config)


def _choice(field: str, options: tuple[str, ...]) -> selector.SelectSelector:
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=list(options), translation_key=field, mode=selector.SelectSelectorMode.LIST))


def _entity(domain: str, excluded: list[str] | None = None) -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domain, exclude_entities=excluded or []))


def flatten(user_input: dict[str, Any]) -> dict[str, Any]:
    """The submitted form as a flat list of options."""
    values = dict(user_input)
    return {**values.pop(ADVANCED, {}), **values}


def form(values: dict[str, Any], excluded_outputs: list[str], *, opened: bool = False) -> vol.Schema:
    """The form filled with ``values``; ``opened`` unfolds the advanced part."""
    current = {'flow_' + key: value for key, value in flow.settings(values).items()}

    def number(field):
        return {vol.Required(field, default=current[field]): _number(field)}

    def entity(field, kind):
        # Not a default: the dialog leaves an emptied field out.
        return {vol.Optional(field, description={'suggested_value': values.get(field)}): kind}

    advanced = {vol.Required('flow_method', default=current['flow_method']): _choice('flow_method', flow.METHODS)}
    for field in RANGES:
        if field not in ('flow_min_flow', 'flow_max_flow'):
            advanced |= number(field)
    advanced |= entity(MODULATION, _entity('sensor'))
    return vol.Schema({
        vol.Required('flow_emitter', default=current['flow_emitter']): _choice('flow_emitter', flow.EMITTERS),
        **number('flow_min_flow'),
        **number('flow_max_flow'),
        vol.Required('flow_learn', default=current['flow_learn']): bool,
        **entity(OUTPUT, _entity('number', excluded_outputs)),
        vol.Required(ADVANCED): section(vol.Schema(advanced), {'collapsed': not opened}),
    })


def check(values: dict[str, Any], output_state, excluded_outputs: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    """(form errors, placeholders) of flat ``values``; the first problem only.

    ``output_state``: state of the chosen output entity, None when unknown.
    """
    for field, (low, high, _step, _unit) in RANGES.items():
        if not low <= values[field] <= high:
            return {field: 'out_of_range'}, {'low': str(low), 'high': str(high)}
    cfg = flow.settings(values)
    output = values.get(OUTPUT)
    if cfg['min_flow'] >= cfg['max_flow']:
        return {'flow_max_flow': 'flow_limits_swapped'}, {}
    if cfg['design_return'] >= cfg['design_flow']:
        return {'flow_design_return': 'flow_return_too_high'}, {}
    # The load span must stay wide enough, otherwise the curve is flat or
    # saturates already in mild weather.
    if 20 - cfg['gains'] - cfg['design_outdoor'] < 10:
        return {'flow_design_outdoor': 'flow_outdoor_too_high'}, {}
    if not output and flow.hand_limits(cfg) is None:
        return {'flow_max_flow': 'invalid_hand_range'}, {}
    if output and not _usable_output(cfg, output, output_state, excluded_outputs):
        return {OUTPUT: 'invalid_flow_output'}, {}
    return {}, {}


def _usable_output(cfg, output: str, state, excluded_outputs: list[str]) -> bool:
    if output in excluded_outputs or not output.startswith('number.'):
        return False
    if state is None or state.state in ('unavailable', 'unknown'):
        return True  # its limits are checked again before every write
    return flow.output_limits(cfg, state.attributes) is not None


def in_advanced(errors: dict[str, str]) -> bool:
    """The problem is in the folded part, so it must be shown unfolded."""
    return any(field in RANGES and field not in ('flow_min_flow', 'flow_max_flow') for field in errors)
