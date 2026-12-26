"""Plain data types exchanged between the SUMO adapter, the Mesa model and the policies.

Every object is a frozen dataclass, so a policy can never modify the state it reads.
Units: seconds (s), metres (m), metres per second (m/s), vehicles (veh), passengers (pax).

Two state objects exist on purpose:

- ``Observation`` holds only what the adapter reads from SUMO in one step.
- ``Snapshot`` is what a policy sees: simulation time plus state that only the Mesa agents
  know (schedule delay, on-board load).

Event times follow SUMO's convention: an event that happens during the step from ``t - dt`` to
``t`` is stamped ``t - dt`` (the same value SUMO writes to ``tripinfo.xml``).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum


class LineType(Enum):
    """Public-transport mode of a bus line."""

    BUS = "bus"
    METROBUS = "metrobus"


@dataclass(frozen=True)
class DepartedBus:
    """A bus that entered the network during the last step.

    Attributes:
        bus_id: SUMO vehicle ID.
        vtype: SUMO vehicle type ID.
        line_id: SUMO ``line`` attribute of the vehicle.
        departure_s: Actual insertion time (s).
        depart_delay_s: Time the insertion waited behind its planned time (s).
    """

    bus_id: str
    vtype: str
    line_id: str
    departure_s: float
    depart_delay_s: float


@dataclass(frozen=True)
class StopArrival:
    """A bus that started dwelling at a stop during the last step.

    Attributes:
        bus_id: SUMO vehicle ID.
        stop_id: SUMO bus stop ID.
        arrival_s: Time the bus stopped (s).
    """

    bus_id: str
    stop_id: str
    arrival_s: float


@dataclass(frozen=True)
class StopDeparture:
    """A bus that left a stop during the last step.

    Attributes:
        bus_id: SUMO vehicle ID.
        stop_id: SUMO bus stop ID.
        departure_s: Time the bus left the stop (s).
    """

    bus_id: str
    stop_id: str
    departure_s: float


@dataclass(frozen=True)
class Observation:
    """State read from SUMO after one simulation step.

    Attributes:
        time_s: Current simulation time (s).
        departed_buses: Buses inserted during the last step.
        stop_arrivals: Buses that started a stop during the last step.
        stop_departures: Buses that ended a stop during the last step.
        arrived_ids: IDs of all vehicles that left the network during the last step.
        jam_veh: Detector ID -> vehicles in the jam on that lane-area detector (veh).
        bus_positions: Speed, lights ahead and next stop of every bus in the network.
        signals: Current phase of one light per controlled signal group (all lights of a group
            switch together).
    """

    time_s: float
    departed_buses: tuple[DepartedBus, ...] = ()
    stop_arrivals: tuple[StopArrival, ...] = ()
    stop_departures: tuple[StopDeparture, ...] = ()
    arrived_ids: tuple[str, ...] = ()
    jam_veh: Mapping[str, int] = field(default_factory=dict)
    bus_positions: tuple[BusPosition, ...] = ()
    signals: tuple[SignalState, ...] = ()


@dataclass(frozen=True)
class UpcomingLight:
    """One traffic light ahead of a bus on its route.

    Attributes:
        tls_id: SUMO traffic light ID.
        link_index: Index of the bus's link in that light's state string.
        distance_m: Distance from the bus to the stop line (m).
    """

    tls_id: str
    link_index: int
    distance_m: float


@dataclass(frozen=True)
class BusPosition:
    """What SUMO reports about one bus in one step.

    Attributes:
        bus_id: SUMO vehicle ID.
        speed_mps: Current speed (m/s).
        lights: Traffic lights ahead on the route, nearest first.
        distance_to_stop_m: Distance to the end of the next bus stop (m); 0 while dwelling,
            infinite if no stop is left.
    """

    bus_id: str
    speed_mps: float
    lights: tuple[UpcomingLight, ...] = ()
    distance_to_stop_m: float = math.inf


@dataclass(frozen=True)
class BusApproach:
    """The signal group a bus reaches next without stopping before it.

    Attributes:
        group_id: Signal group ID.
        phase_index: Phase that gives green to the bus there.
        stop_line_m: Distance to the first light of the group that can stop the bus (m).
        clear_m: Distance to the last consecutive light served by the same phase (m). Once the
            bus has passed it, it no longer needs that phase.
    """

    group_id: str
    phase_index: int
    stop_line_m: float
    clear_m: float


@dataclass(frozen=True)
class SignalPhase:
    """One phase of a static SUMO signal program.

    Attributes:
        state: SUMO state string, one letter per controlled link.
        duration_s: Programmed duration (s).
    """

    state: str
    duration_s: float


@dataclass(frozen=True)
class SignalState:
    """Current phase of one controlled traffic light.

    Attributes:
        tls_id: SUMO traffic light ID.
        phase_index: Index of the current phase in the program.
        spent_s: Time already spent in the current phase (s).
        remaining_s: Time until SUMO switches to the next phase (s).
    """

    tls_id: str
    phase_index: int
    spent_s: float
    remaining_s: float


@dataclass(frozen=True)
class BusState:
    """What a policy knows about one bus.

    Attributes:
        bus_id: SUMO vehicle ID.
        line_id: Line the bus serves.
        line_type: Conventional bus or MetroBus.
        schedule_delay_s: Delay at the last checkpoint (s); positive means late. The first
            checkpoint is the entry into the network, the next ones are the stops that have a
            reference time.
        load_pax: Passengers on board, ``None`` if loads are switched off.
        speed_mps: Current speed (m/s).
        approach: Signal group the bus reaches next, ``None`` if there is none or if the bus
            will dwell at a stop first (green would then be wasted).
    """

    bus_id: str
    line_id: str
    line_type: LineType
    schedule_delay_s: float
    load_pax: int | None
    speed_mps: float = 0.0
    approach: BusApproach | None = None


@dataclass(frozen=True)
class ApproachState:
    """Queue on one monitored approach.

    Attributes:
        approach_id: Approach name from the signal-group file.
        group_id: Signal group the approach leads to.
        phase_index: Phase that gives green to the approach.
        queue_veh: Vehicles in the jam on the approach's busiest lane (veh).
        capacity_veh: Vehicles that fit on the approach's shortest detector (veh).
    """

    approach_id: str
    group_id: str
    phase_index: int
    queue_veh: int
    capacity_veh: int


@dataclass(frozen=True)
class Snapshot:
    """State handed to a policy at one decision step.

    Attributes:
        time_s: Current simulation time (s).
        buses: Buses currently in the network.
        approaches: Queues on the monitored approaches.
        signals: Current phase of each controlled signal group, by group ID.
        vehicle_phases: Phases in which vehicles have green, by group ID. A mid-block crossing
            has only one; its other green serves pedestrians.
    """

    time_s: float
    buses: tuple[BusState, ...] = ()
    approaches: tuple[ApproachState, ...] = ()
    signals: Mapping[str, SignalState] = field(default_factory=dict)
    vehicle_phases: Mapping[str, frozenset[int]] = field(default_factory=dict)


class RequestKind(Enum):
    """Kind of signal priority a controller can give to a bus."""

    EXTEND_GREEN = "extend_green"
    EARLY_GREEN = "early_green"


@dataclass(frozen=True)
class RivalComparison:
    """How a bus compares with the best bus that needs another phase (S2 only).

    Attributes:
        rival_id: SUMO vehicle ID of the rival.
        score: Score of the requesting bus under the competition rule.
        rival_score: Score of the rival.
        won: Whether the requesting bus goes first. If not, nobody gets priority.
    """

    rival_id: str
    score: float
    rival_score: float
    won: bool


@dataclass(frozen=True)
class PriorityRequest:
    """A policy's request to serve one bus first at one signal group.

    A request is only a wish: the group's controller checks it against the safety envelope and
    may grant, clip or deny it.

    Attributes:
        group_id: Signal group ID.
        bus_id: SUMO vehicle ID of the bus.
        phase_index: Phase the bus needs.
        eta_s: Estimated time for the bus to reach the first stop line (s).
        clear_time_s: Estimated time until the bus has passed the last light that needs this
            phase, including the clearance margin (s).
        rival: Comparison with a competing bus, ``None`` without one. A lost comparison is only
            logged, never served.
    """

    group_id: str
    bus_id: str
    phase_index: int
    eta_s: float
    clear_time_s: float
    rival: RivalComparison | None = None


@dataclass(frozen=True)
class SignalCommand:
    """Instruction for SUMO: set the remaining duration of a light's current phase.

    Attributes:
        tls_id: SUMO traffic light ID.
        remaining_s: New remaining duration of the current phase (s).
    """

    tls_id: str
    remaining_s: float


class PolicyEvent(Enum):
    """Event types written to ``policy_log.csv``."""

    GRANTED = "granted"
    CLIPPED = "clipped"
    DENIED = "denied"
    ENDED = "ended"
    RECOVERY = "recovery"


@dataclass(frozen=True)
class PolicyLogRecord:
    """One row of ``policy_log.csv``: a decision of a signal-group controller.

    A row is written when the decision for a bus changes, not at every step.

    Attributes:
        time_s: Simulation time of the decision (s).
        group_id: Signal group ID.
        event: ``granted``, ``clipped`` (early green stopped by a minimum green), ``denied``,
            ``ended`` (the bus no longer needs the phase, or the phase is over), or ``recovery``
            (cycle recovery adjusted a green phase; no bus columns).
        bus_id: SUMO vehicle ID of the bus.
        line_type: ``bus`` or ``metrobus``.
        request_kind: ``extend_green`` or ``early_green``; empty for ``ended``.
        schedule_delay_s: Bus schedule delay at the decision (s), empty if the bus has left.
        load_pax: Bus load at the decision (pax), empty if unknown.
        eta_s: Estimated time to the stop line (s), empty for ``ended``.
        phase_index: Current phase index of the group.
        remaining_before_s: Remaining phase time before the decision (s).
        remaining_after_s: Remaining phase time after the decision (s).
        extension_s: Green added (positive) or removed (negative) by this decision (s).
        reason: Why a request was clipped or denied, or how the priority ended.
        rival_id: Bus it was compared with (S2), empty without a rival.
        score: Score of ``bus_id`` under the competition rule.
        rival_score: Score of the rival.
        competition: ``won`` or ``lost``; empty without a rival.
    """

    time_s: float
    group_id: str
    event: str
    bus_id: str
    line_type: str
    request_kind: str
    schedule_delay_s: float | None
    load_pax: int | None
    eta_s: float | None
    phase_index: int
    remaining_before_s: float
    remaining_after_s: float
    extension_s: float
    reason: str
    rival_id: str = ""
    score: float | None = None
    rival_score: float | None = None
    competition: str = ""


@dataclass(frozen=True)
class StopVisitRecord:
    """One row of ``bus_stops.csv``: one bus at one stop.

    Attributes:
        bus_id: SUMO vehicle ID.
        line_id: Line the bus serves.
        line_type: ``bus`` or ``metrobus``.
        stop_id: SUMO bus stop ID.
        planned_arrival_s: Reference arrival time (s), ``None`` without a reference timetable.
        arrival_s: Actual arrival time (s).
        departure_s: Actual departure time (s).
        dwell_s: ``departure_s - arrival_s`` (s).
        schedule_delay_s: ``arrival_s - planned_arrival_s`` (s), ``None`` without reference.
        load_pax: Passengers on board when leaving, ``None`` if unknown.
    """

    bus_id: str
    line_id: str
    line_type: str
    stop_id: str
    planned_arrival_s: float | None
    arrival_s: float
    departure_s: float
    dwell_s: float
    schedule_delay_s: float | None
    load_pax: int | None


@dataclass(frozen=True)
class BusTripRecord:
    """One row of ``bus_trips.csv``: one complete bus trip through the network.

    Attributes:
        bus_id: SUMO vehicle ID.
        line_id: Line the bus serves.
        line_type: ``bus`` or ``metrobus``.
        planned_departure_s: Time at which the bus should have entered according to its schedule
            (s): insertion time minus insertion delay minus initial delay.
        entry_time_s: Actual insertion time (s).
        exit_time_s: Time the bus left the network (s).
        travel_time_s: ``exit_time_s - entry_time_s`` (s).
        planned_travel_time_s: Reference travel time (s), ``None`` without reference.
        total_delay_s: ``exit_time_s - (planned_departure_s + planned_travel_time_s)`` (s),
            ``None`` without reference.
        stops_served: Number of stops where the bus dwelt.
        load_pax: Passengers on board, ``None`` if unknown.
        initial_delay_s: Delay the bus already had when it reached the network (s).
    """

    bus_id: str
    line_id: str
    line_type: str
    planned_departure_s: float
    entry_time_s: float
    exit_time_s: float
    travel_time_s: float
    planned_travel_time_s: float | None
    total_delay_s: float | None
    stops_served: int
    load_pax: int | None
    initial_delay_s: float
