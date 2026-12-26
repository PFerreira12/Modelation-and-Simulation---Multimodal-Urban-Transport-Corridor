"""Tests for the Mesa step loop and bus agent lifecycle, using a fake simulator instead of SUMO."""

from __future__ import annotations

import pytest

from src.model.agents.bus import BusAgent
from src.model.config import BusSettings, SafetyParams
from src.model.corridor_model import CorridorModel
from src.model.distributions import Uniform
from src.model.policies.fixed import FixedPolicy
from src.model.signal_groups import (
    Approach,
    GroupLight,
    QueueDetector,
    SignalGroup,
    build_plan,
)
from src.model.types import (
    ApproachState,
    BusApproach,
    BusPosition,
    DepartedBus,
    LineType,
    Observation,
    PriorityRequest,
    SignalCommand,
    SignalPhase,
    SignalState,
    Snapshot,
    StopArrival,
    StopDeparture,
    UpcomingLight,
)

BUSES = BusSettings(
    vtypes={"bus": LineType.BUS, "metrobus": LineType.METROBUS},
    timetable_pattern=None,
)
SAFETY = SafetyParams(
    min_green_s=10.0,
    max_extension_s=10.0,
    max_cross_red_s=90.0,
    lockout_s=60.0,
    cycle_recovery=False,  # envelope rules are tested one at a time; recovery has own tests
)


class FakeSimulator:
    """Stand-in for the TraCI adapter: time jumps to the target; events are scripted by time."""

    def __init__(self, events: dict[float, dict[str, tuple]] | None = None) -> None:
        self.time_s = 0.0
        self.targets: list[float] = []
        self.commands: list = []
        self._events = events or {}

    def observe(self) -> Observation:
        return Observation(time_s=self.time_s, **self._events.get(self.time_s, {}))

    def apply(self, commands) -> None:
        self.commands.extend(commands)

    def advance(self, target_time_s: float) -> None:
        self.targets.append(target_time_s)
        self.time_s = target_time_s


class ScriptedPolicy:
    """Returns the same requests at every step."""

    def __init__(self, *requests: PriorityRequest) -> None:
        self._requests = list(requests)

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        return self._requests


class RecordingPolicy:
    def __init__(self) -> None:
        self.snapshots: list[Snapshot] = []

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        self.snapshots.append(snapshot)
        return []


APPROACHES = (
    Approach(
        "X_main_1",
        0,
        (
            QueueDetector("main_l1", ("a_1",), start_m=0.0, length_m=75.0),
            QueueDetector("main_l2", ("a_2",), start_m=0.0, length_m=50.0),
        ),
    ),
    Approach("X_side_1", 1, (QueueDetector("side_l1", ("b_1",), 0.0, 100.0),)),
)
GROUP = SignalGroup(
    "X", (GroupLight("main"), GroupLight("side")), {0: 0.0, 1: 0.0}, approaches=APPROACHES
)
NO_QUEUES = {"main_l1": 0, "main_l2": 0, "side_l1": 0}
PLAN = build_plan(
    GROUP,
    {
        "main": (SignalPhase("G", 40.0), SignalPhase("r", 50.0)),
        "side": (SignalPhase("r", 40.0), SignalPhase("G", 50.0)),
    },
)


def _model(
    simulator: FakeSimulator, policy=None, end_s: float = 3.0, plans=(), **bus_values: Uniform
) -> CorridorModel:
    return CorridorModel(
        simulator,
        policy or FixedPolicy(),
        buses=BUSES,
        step_length_s=0.5,
        end_s=end_s,
        seed=1,
        safety=SAFETY,
        vehicle_spacing_m=7.0,
        plans=plans,
        **bus_values,
    )


def test_loop_advances_one_step_at_a_time_until_the_horizon() -> None:
    simulator = FakeSimulator()
    model = _model(simulator)
    model.run()
    assert simulator.targets == [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
    assert model.time_s == 3.0
    assert not model.running


def test_loop_stops_without_advancing_when_already_at_the_horizon() -> None:
    simulator = FakeSimulator()
    simulator.time_s = 10.0
    _model(simulator, end_s=10.0).run()
    assert simulator.targets == []


@pytest.mark.parametrize("group_ids", [("unknown",), ("X", "X")])
def test_requests_without_a_controller_or_twice_for_a_group_fail_loudly(
    group_ids: tuple[str, ...],
) -> None:
    requests = [PriorityRequest(group_id, "b1", 0, 5.0, 8.0) for group_id in group_ids]
    signals = (SignalState("main", 0, 30.0, 10.0),)
    simulator = FakeSimulator({0.0: {"signals": signals, "jam_veh": NO_QUEUES}})
    with pytest.raises(ValueError, match="one request per controlled group"):
        _model(simulator, ScriptedPolicy(*requests), plans=[PLAN]).step()


def test_a_bus_approach_and_a_group_command_go_through_the_whole_step() -> None:
    lights = (UpcomingLight("side", 0, 40.0), UpcomingLight("main", 0, 90.0))
    events = {
        0.0: {
            "departed_buses": (DepartedBus("b1", "bus", "L1", 0.0, 0.0),),
            "bus_positions": (BusPosition("b1", 10.0, lights),),
            "signals": (SignalState("main", 1, 45.0, 3.0),),
            "jam_veh": NO_QUEUES,
        }
    }
    simulator = FakeSimulator(events)
    request = PriorityRequest("X", "b1", phase_index=1, eta_s=4.0, clear_time_s=6.0)
    model = _model(simulator, ScriptedPolicy(request), plans=[PLAN])
    model.step()
    (bus,) = model.agents_by_type[BusAgent]
    assert bus.state().approach == BusApproach("X", 1, 40.0, 40.0)
    assert simulator.commands == [SignalCommand("main", 6.0), SignalCommand("side", 6.0)]
    assert model.controllers["X"].activations == 1


def test_fixed_policy_never_requests_priority() -> None:
    assert FixedPolicy().decide(Snapshot(time_s=42.0)) == []


def test_bus_lifecycle_creates_agent_records_stop_and_trip_then_removes_agent() -> None:
    events = {
        0.5: {"departed_buses": (DepartedBus("m1", "metrobus", "M1", 0.0, 0.0),)},
        1.0: {"stop_arrivals": (StopArrival("m1", "stop_A", 0.5),)},
        2.0: {"stop_departures": (StopDeparture("m1", "stop_A", 1.5),)},
        2.5: {"arrived_ids": ("m1", "car_7")},
    }
    policy = RecordingPolicy()
    model = _model(
        FakeSimulator(events),
        policy,
        initial_delay=Uniform(30.0, 30.0),
        load=Uniform(12.6, 12.6),
    )
    model.run()

    by_time = {snapshot.time_s: snapshot for snapshot in policy.snapshots}
    assert by_time[0.0].buses == ()
    (bus_state,) = by_time[1.0].buses
    assert bus_state.bus_id == "m1"
    assert bus_state.line_type is LineType.METROBUS
    assert (bus_state.load_pax, bus_state.schedule_delay_s) == (13, 30.0)
    assert by_time[2.5].buses == ()

    (visit,) = model.stop_visits
    assert visit.stop_id == "stop_A"
    assert (visit.arrival_s, visit.departure_s, visit.dwell_s) == (0.5, 1.5, 1.0)
    (trip,) = model.bus_trips
    assert trip.exit_time_s == 2.0  # observed at 2.5, stamped with the start of that step
    assert trip.stops_served == 1
    assert model.buses_in_network == 0
    assert not list(model.agents_by_type.get(BusAgent, []))


def test_snapshot_gives_the_busiest_lane_and_the_shortest_detector_of_each_approach() -> None:
    jams = {"main_l1": 3, "main_l2": 5, "side_l1": 7}
    signals = (SignalState("main", 0, 30.0, 10.0),)
    simulator = FakeSimulator({0.0: {"jam_veh": jams, "signals": signals}})
    policy = RecordingPolicy()
    _model(simulator, policy, plans=[PLAN]).step()
    (snapshot,) = policy.snapshots
    assert snapshot.approaches == (
        ApproachState("X_main_1", "X", phase_index=0, queue_veh=5, capacity_veh=7),
        ApproachState("X_side_1", "X", phase_index=1, queue_veh=7, capacity_veh=14),
    )
    assert snapshot.vehicle_phases == {"X": frozenset({0, 1})}
