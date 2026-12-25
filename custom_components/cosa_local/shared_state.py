"""What the parts of one loaded entry share: every field, with its value at start.

``EntryRuntime`` inherits this. The statistics, the flow advisor, the entities
and the panel read and set these fields; none is added later on the fly.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any


class SharedState:
    closed = False
    simulation = False

    # Set by the Home Assistant layer (__init__.py).
    local_now: Callable[[], datetime] = staticmethod(datetime.now)  # in Home Assistant's time zone
    create_task: Callable[..., Any] | None = None
    on_listener_failed: Callable[[], Any] | None = None  # Repairs notice and reload
    remove_tick: Callable[[], None] | None = None
    remove_control_tick: Callable[[], None] | None = None
    remove_flow_tick: Callable[[], None] | None = None
    clock_issue_remove: Callable[[], None] | None = None
    service_issue_remove: Callable[[], None] | None = None
    bootstrap_issue_remove: Callable[[], None] | None = None
    bootstrap_issue_check: Callable[[], Any] | None = None

    # Device.
    auto: Any = None  # startup data of an automatic device entry
    services: Any = None  # local DNS and clock helpers
    pairing_ip: str | None = None  # address from the options; pairing logins only from there
    local_control: Any = None  # manual hold and program run by Home Assistant
    templates: Any = None  # the user's own weekly programs (templates.py)

    # Boiler water (flow_ha.py, number.py, select.py).
    flow_advisor: Any = None
    flow_report: dict | None = None  # latest advice, as the panel shows it
    boiler_set: float | None = None  # flow temperature set by hand on the boiler
    boiler_mode = 'follow'  # 'follow' the recommendation or keep it 'fixed'

    # Heating statistics (statistics_ha.py).
    statistics: Any = None  # None: the history could not be read
    statistics_hass: Any = None
    statistics_entry: Any = None
    statistics_store: Any = None
    statistics_lock: Any = None
    statistics_failed = False  # the saved history could not be read
    statistics_pending = False  # a delayed save is scheduled
    statistics_closing = False
    statistics_sealed: float = 0  # earlier hours are in the files of their months
    statistics_months: Any = None  # {month: what its file holds}
    statistics_archiving = False
    statistics_saved_at = 0.0
    clearing = False  # the user is deleting the history
    history_outdoor = True  # outdoor temperature was recorded at the last sample

    simulated_cold: list | None = None  # simulation: made-up coldest hours for the flow advice

    # A clock that does not fit the saved history: record separately until settled.
    statistics_offset: float | None = None  # wall clock minus elapsed time, trusted
    statistics_jump: tuple[float, float] | None = None  # (new offset, elapsed when first seen)
    statistics_boot: Any = None  # saved history, untouched so far
    statistics_gap: tuple[float, float] | None = None  # (seconds switched off, elapsed at start)
    statistics_shadow: Any = None  # records made on the doubted clock
    shadow_offset = 0.0
    statistics_clock_issue = False  # the user is being asked
