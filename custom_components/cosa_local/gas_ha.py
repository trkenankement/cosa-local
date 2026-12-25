"""The gas source: read from Home Assistant's Energy page, chosen in the settings, never written.

Whatever is entered there, bills or a meter, in m³, kWh or another unit that the
Energy page takes for gas, is read from Home Assistant's long-term statistics.
It is shown in its own unit. A unit that cannot be converted is still compared
with itself: the shares do not depend on the unit.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, NamedTuple

from homeassistant.core import HomeAssistant
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter, VolumeConverter
import probatio as vol

from . import gas

SOURCE, ENABLED, FACTOR, DATES = 'gas_statistic', 'gas_enabled', 'gas_kwh_per_m3', 'gas_dates'
DEFAULTS = {ENABLED: True, FACTOR: gas.KWH_PER_M3, DATES: gas.DATES[0]}
UNKNOWN = '–'  # the same in every language
READ_DAYS = 800  # two winters and the summer between them
UNITS = {'energy': 'kWh', 'volume': 'm³'}  # Home Assistant converts to these


class Source(NamedTuple):
    statistic: str
    cost: str | None
    name: str


async def sources(hass: HomeAssistant) -> list[Source]:
    """Gas sources of the Energy page."""
    if 'energy' not in hass.config.components or 'recorder' not in hass.config.components:
        return []
    from homeassistant.components.energy.data import async_get_manager

    data = (await async_get_manager(hass)).data or {}
    calculated = hass.data.get('energy', {}).get('cost_sensors', {})
    found = []
    for item in data.get('energy_sources', []):
        statistic = item.get('stat_energy_from')
        if item.get('type') != 'gas' or not statistic:
            continue
        state = hass.states.get(statistic)
        name = item.get('name') or (state.name if state is not None else statistic)
        # With a price instead of a cost, the Energy page has its own sensor for the money.
        found.append(Source(statistic, item.get('stat_cost') or calculated.get(statistic), name))
    return found


def pick(options, known: list[Source]) -> Source | None:
    """The chosen source, else the only one."""
    if not options.get(ENABLED, DEFAULTS[ENABLED]):
        return None
    wanted = options.get(SOURCE)
    if wanted:
        return next((source for source in known if source.statistic == wanted), None)
    return known[0] if len(known) == 1 else None


def why_none(options, known: list[Source]) -> str:
    if not options.get(ENABLED, DEFAULTS[ENABLED]):
        return 'off'
    if not known:
        return 'no_source'
    return 'gone' if options.get(SOURCE) else 'choose'


async def read(hass: HomeAssistant, options) -> dict[str, Any]:
    """{'status', 'name', 'unit', 'per_kwh', 'converted', 'currency', 'factor', 'periods'}.

    ``unit`` is the source's own, ``per_kwh`` how many of it are 1 kWh. Not
    ``converted``: the amounts of the periods are in the own unit, whatever it is.
    """
    known = await sources(hass)
    source = pick(options, known)
    factor = float(options.get(FACTOR, DEFAULTS[FACTOR]))
    if source is None:
        return {'status': why_none(options, known), 'factor': factor, 'periods': []}
    from homeassistant.components.recorder import get_instance

    now = dt_util.now()
    rows, about = await get_instance(hass).async_add_executor_job(_statistics, hass, source, now)
    result = {
        'status': 'ready',
        'name': source.name,
        'factor': factor,
        'currency': hass.config.currency,
        'periods': [],
    }
    if source.statistic not in about:
        return {**result, 'status': 'empty'}
    kind, unit = about[source.statistic]
    if kind is None:
        factor = 1.0
    daily = _per_day(rows.get(source.statistic, []))
    costs = _per_day(rows.get(source.cost, [])) if source.cost else {}
    result.update(unit=unit, per_kwh=_per_kwh(kind, unit, factor), converted=kind is not None)
    result['periods'] = gas.periods(
        daily, costs, kind == 'volume', factor, now.date(), options.get(DATES, DEFAULTS[DATES])
    )
    if not result['periods']:
        result['status'] = 'empty'
    return result


def _statistics(hass: HomeAssistant, source: Source, now: datetime):
    """Runs in the recorder's thread: (rows of each statistic by day, ('volume', 'energy' or None, unit) of each)."""
    from homeassistant.components.recorder.statistics import get_metadata, statistics_during_period

    ids = {statistic for statistic in (source.statistic, source.cost) if statistic}
    about: dict[str, tuple[str | None, str]] = {}
    for statistic, (_number, meta) in get_metadata(hass, statistic_ids=ids).items():
        unit, unit_class = meta.get('unit_of_measurement') or '', meta.get('unit_class')
        if unit_class not in UNITS:  # an imported statistic may name only its unit
            unit_class = next((kind for kind, base in UNITS.items() if base == unit), None)
        about[statistic] = unit_class, unit
    start = dt_util.start_of_local_day(now - timedelta(days=READ_DAYS))
    return statistics_during_period(hass, start, None, ids, 'day', UNITS, {'change'}), about


def _per_kwh(kind: str | None, unit: str, factor: float) -> float:
    if kind is None:
        return 1.0
    converter = VolumeConverter if kind == 'volume' else EnergyConverter
    return converter.convert(1 / factor if kind == 'volume' else 1.0, UNITS[kind], unit)


def _per_day(rows) -> dict[date, float]:
    days: dict[date, float] = {}
    for row in rows:
        change = row.get('change')
        if change:
            day = dt_util.as_local(dt_util.utc_from_timestamp(row['start'])).date()
            days[day] = days.get(day, 0.0) + change
    return days


# ---- settings ----


async def form(hass: HomeAssistant, options) -> vol.Schema:
    known = {source.statistic: source.name for source in await sources(hass)}
    chosen = options.get(SOURCE)
    if chosen and chosen not in known:
        known[chosen] = chosen  # removed from the Energy page; stays visible until another one is chosen
    fields: dict[Any, Any] = {vol.Required(ENABLED, default=options.get(ENABLED, DEFAULTS[ENABLED])): bool}
    # Shown without a source too: its text tells where to add one.
    fields[vol.Optional(SOURCE, description={'suggested_value': chosen})] = selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[selector.SelectOptionDict(value=key, label=name) for key, name in known.items()],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )
    fields[vol.Required(DATES, default=options.get(DATES, DEFAULTS[DATES]))] = selector.SelectSelector(
        selector.SelectSelectorConfig(options=list(gas.DATES), translation_key='gas_dates')
    )
    low, high = gas.FACTOR_LIMITS
    fields[vol.Required(FACTOR, default=options.get(FACTOR, DEFAULTS[FACTOR]))] = selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low, max=high, step=0.01, unit_of_measurement='kWh/m³', mode=selector.NumberSelectorMode.BOX
        )
    )
    return vol.Schema(fields)


def merged(options, user_input) -> dict[str, Any]:
    """The options with the answers of the form; what is not chosen is not stored."""
    kept = {key: value for key, value in options.items() if key not in (SOURCE, *DEFAULTS)}
    answers = {key: value for key, value in user_input.items() if value not in (None, '')}
    return {**kept, **{key: value for key, value in answers.items() if value != DEFAULTS.get(key)}}


async def in_use(hass: HomeAssistant, options) -> str:
    """Name of the source in use, chosen or automatic."""
    source = pick(options, await sources(hass))
    return source.name if source is not None else UNKNOWN
