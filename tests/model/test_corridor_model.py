"""Tests for the Mesa step loop and bus agent lifecycle, using a fake simulator instead of SUMO."""

from __future__ import annotations

import pytest

from src.model.agents.bus import BusAgent
from src.model.config import ApproachConfig, BusSettings, SafetyParams
from src.model.corridor_model import CorridorModel
from src.model.policies.fixed import FixedPolicy
from src.model.types import (
    ApproachRole,
    DepartedBus,
    LineType,
    Observation,
    PriorityRequest,
    RequestKind,
    Snapshot,
    StopArrival,
    StopDeparture,
)

BUSES = BusSettings(
    vtypes={"bus": LineType.BUS, "metrobus": LineType.METROBUS},
    load_pax={LineType.BUS: 40, LineType.METROBUS: 80},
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


class AlwaysRequestingPolicy:
    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        return [PriorityRequest("tls", "bus", RequestKind.EXTEND_GREEN)]


class RecordingPolicy:
    def __init__(self) -> None:
        self.snapshots: list[Snapshot] = []

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        self.snapshots.append(snapshot)
        return []


def _model(simulator: FakeSimulator, policy=None, end_s: float = 3.0) -> CorridorModel:
    return CorridorModel(
        simulator,
        policy or FixedPolicy(),
        buses=BUSES,
        step_length_s=0.5,
        end_s=end_s,
        seed=1,
        safety=SAFETY,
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


def test_requests_for_a_light_without_controller_fail_loudly() -> None:
    model = _model(FakeSimulator(), AlwaysRequestingPolicy(), end_s=5.0)
    with pytest.raises(ValueError, match="without a controller"):
        model.step()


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
    model = _model(FakeSimulator(events), policy)
    model.run()

    by_time = {snapshot.time_s: snapshot for snapshot in policy.snapshots}
    assert by_time[0.0].buses == ()
    (bus_state,) = by_time[1.0].buses
    assert bus_state.bus_id == "m1"
    assert bus_state.line_type is LineType.METROBUS
    assert bus_state.load_pax == 80
    assert by_time[2.5].buses == ()

    (visit,) = model.stop_visits
    assert visit.stop_id == "stop_A"
    assert (visit.arrival_s, visit.departure_s, visit.dwell_s) == (0.5, 1.5, 1.0)
    (trip,) = model.bus_trips
    assert trip.exit_time_s == 2.0  # observed at 2.5, stamped with the start of that step
    assert trip.stops_served == 1
    assert model.buses_in_network == 0
    assert not list(model.agents_by_type.get(BusAgent, []))


def test_snapshot_sums_detector_queues_per_approach() -> None:
    approaches = (
        ApproachConfig("J1_EB", "J1", ApproachRole.MAIN, ("a_0", "a_1"), detector_length_m=80.0),
        ApproachConfig("J1_SB", "J1", ApproachRole.CROSS, ("b_0",), detector_length_m=80.0),
    )
    jams = {"e2_a_0": 3, "e2_a_1": 2, "e2_b_0": 7}
    events = {0.0: {"jam_veh": jams}, 0.5: {"jam_veh": jams}}
    policy = RecordingPolicy()
    CorridorModel(
        FakeSimulator(events),
        policy,
        buses=BUSES,
        step_length_s=0.5,
        end_s=1.0,
        seed=1,
        safety=SAFETY,
        approaches=approaches,
    ).run()
    main, cross = policy.snapshots[0].approaches
    assert (main.approach_id, main.role, main.queue_veh) == ("J1_EB", ApproachRole.MAIN, 5)
    assert (cross.approach_id, cross.role, cross.queue_veh) == ("J1_SB", ApproachRole.CROSS, 7)
