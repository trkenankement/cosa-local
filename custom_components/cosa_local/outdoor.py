"""One reading of an outdoor temperature source, shared by every consumer.

The device's weather answer (``__init__``), the flow advisor and, through it,
the statistics and the efficiency estimate all read the source here. Pure
Python, so it is tested without Home Assistant.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

CELSIUS, FAHRENHEIT, KELVIN = '°C', '°F', 'K'
LOW, HIGH = -50.0, 45.0     # plausible outdoor range in C; anything else is no reading


def pick_source(wanted: str | None, get_state, weather_states):
    """State of the outdoor source, or None: the entity chosen in the options,
    else the only ``weather`` entity. With several weather entities and none
    chosen there is no source, so every consumer reads the same entity (never
    whichever one Home Assistant happens to list first).
    """
    if wanted:
        return get_state(wanted)
    return weather_states[0] if len(weather_states) == 1 else None


def to_celsius(value: float, unit: str) -> float | None:
    if unit == CELSIUS:
        return value
    if unit == FAHRENHEIT:
        return (value - 32) * 5 / 9
    if unit == KELVIN:
        return value - 273.15
    return None


def read_state(domain: str, state: str, attrs: Mapping[str, Any], *,
               default_unit: str | None, ha_unit: str) -> float | None:
    """Celsius from a ``weather`` entity or a temperature sensor, else None.

    ``default_unit`` is assumed for a sensor that reports none (None: such a
    sensor is rejected). ``ha_unit`` is Home Assistant's unit system, used by
    a weather entity that names no unit.
    """
    if state in ('unknown', 'unavailable'):
        return None
    if domain == 'weather':
        raw, unit = attrs.get('temperature'), attrs.get('temperature_unit') or ha_unit
    else:
        raw, unit = state, attrs.get('unit_of_measurement') or default_unit
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or unit is None:
        return None
    value = to_celsius(value, unit)
    if value is None or not LOW <= value <= HIGH:
        return None
    return value
