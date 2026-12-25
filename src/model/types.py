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

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum


class LineType(Enum):
    """Public-transport mode of a bus line."""

    BUS = "bus"
    METROBUS = "metrobus"


class ApproachRole(Enum):
    """Whether an approach belongs to the bus corridor or to a cross street."""

    MAIN = "main"
    CROSS = "cross"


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
        bus_positions: Position of every bus in the network relative to its next controlled
            traffic light.
        signals: Current phase of every controlled traffic light.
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
class BusPosition:
    """Where a bus is relative to the next traffic light the Mesa layer controls.

    Attributes:
        bus_id: SUMO vehicle ID.
        speed_mps: Current speed (m/s).
        at_stop: Whether the bus is dwelling at a bus stop.
        next_tls_id: Next controlled traffic light on the route, ``None`` if there is none.
        link_index: Index of the bus's link in that light's state string.
        distance_to_tls_m: Distance to that light's stop line (m).
        link_state: Current signal for the bus's link (SUMO letter: ``G``/``g`` green,
            ``y`` yellow, ``r`` red, ...).
        stop_before_tls: Whether the bus will serve a stop before reaching that light; priority
            would then be wasted, because the bus dwells first.
    """

    bus_id: str
    speed_mps: float
    at_stop: bool
    next_tls_id: str | None = None
    link_index: int | None = None
    distance_to_tls_m: float | None = None
    link_state: str | None = None
    stop_before_tls: bool = False


@dataclass(frozen=True)
class SignalPhase:
    """One phase of a static SUMO signal program.

    Attributes:
        state: SUMO state string, one letter per controlled link.
        duration_s: Programmed duration (s).
    """

    state: str
    duration_s: float

    @property
    def is_green(self) -> bool:
        """True for a phase that gives green to some link and holds no yellow.

        Only such phases may be extended or shortened; yellow and all-red phases are never
        modified, so SUMO's intergreen times always run in full.
        """
        return any(letter in "Gg" for letter in self.state) and "y" not in self.state.lower()

    def serves_link(self, link_index: int) -> bool:
        """True if the link has green in this phase."""
        return self.state[link_index] in "Gg"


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
        schedule_delay_s: Delay against the reference timetable at the last checkpoint (s);
            positive means late. ``None`` if the line has no reference times.
        load_pax: Passengers on board, ``None`` if unknown.
        position: Latest position relative to the next controlled light, ``None`` before the
            first observation after insertion.
    """

    bus_id: str
    line_id: str
    line_type: LineType
    schedule_delay_s: float | None
    load_pax: int | None
    position: BusPosition | None = None


@dataclass(frozen=True)
class ApproachState:
    """Queue on one monitored approach.

    Attributes:
        approach_id: Approach name from the network config.
        tls_id: Traffic light the approach leads to.
        role: Main corridor or cross street.
        queue_veh: Vehicles in the jam, summed over the approach's lanes (veh).
    """

    approach_id: str
    tls_id: str
    role: ApproachRole
    queue_veh: int


@dataclass(frozen=True)
class Snapshot:
    """State handed to a policy at one decision step.

    Attributes:
        time_s: Current simulation time (s).
        buses: Buses currently in the network.
        approaches: Queues on the monitored approaches.
        signals: Current phase of each controlled traffic light, by ID.
    """

    time_s: float
    buses: tuple[BusState, ...] = ()
    approaches: tuple[ApproachState, ...] = ()
    signals: Mapping[str, SignalState] = field(default_factory=dict)


class RequestKind(Enum):
    """Kind of signal priority a policy can request for a bus."""

    EXTEND_GREEN = "extend_green"
    EARLY_GREEN = "early_green"


@dataclass(frozen=True)
class PriorityRequest:
    """A policy's request to give priority to one bus at one traffic light.

    A request is only a wish: the traffic-light controller checks it against the safety
    envelope and may grant, clip or deny it.

    Attributes:
        tls_id: SUMO traffic light ID.
        bus_id: SUMO vehicle ID of the bus.
        kind: Green extension or early green.
        extension_s: Green time wanted beyond the current end of the phase (s); 0 for early
            green.
        eta_s: Estimated time for the bus to reach the stop line (s).
    """

    tls_id: str
    bus_id: str
    kind: RequestKind
    extension_s: float = 0.0
    eta_s: float = 0.0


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
    """One row of ``policy_log.csv``: a decision of a traffic-light controller.

    A row is written when the decision for a bus changes, not at every step.

    Attributes:
        time_s: Simulation time of the decision (s).
        tls_id: SUMO traffic light ID.
        event: ``granted``, ``clipped`` (granted with less than requested), ``denied``,
            ``ended`` (the bus passed the stop line or left), or ``recovery`` (cycle recovery
            adjusted a green phase; no bus columns).
        bus_id: SUMO vehicle ID of the bus.
        line_type: ``bus`` or ``metrobus``.
        request_kind: ``extend_green`` or ``early_green``; empty for ``ended``.
        schedule_delay_s: Bus schedule delay at the decision (s), empty if unknown.
        load_pax: Bus load at the decision (pax), empty if unknown.
        eta_s: Estimated time to the stop line (s), empty for ``ended``.
        phase_index: Current phase index of the light.
        remaining_before_s: Remaining phase time before the decision (s).
        remaining_after_s: Remaining phase time after the decision (s).
        extension_s: Green added (positive) or removed (negative) by this decision (s).
        reason: Why a request was clipped or denied, or how the priority ended.
    """

    time_s: float
    tls_id: str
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
        planned_departure_s: Scheduled insertion time (s).
        entry_time_s: Actual insertion time (s).
        exit_time_s: Time the bus left the network (s).
        travel_time_s: ``exit_time_s - entry_time_s`` (s).
        planned_travel_time_s: Reference travel time (s), ``None`` without reference.
        total_delay_s: ``exit_time_s - (planned_departure_s + planned_travel_time_s)`` (s),
            ``None`` without reference.
        stops_served: Number of stops where the bus dwelt.
        load_pax: Passengers on board, ``None`` if unknown.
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
