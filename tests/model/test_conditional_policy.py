"""Tests for the S2 conditions (no SUMO needed)."""

from __future__ import annotations

import dataclasses
import math
import random

import pytest

from src.model.config import ConditionalParams, DetectionParams
from src.model.policies.bus_priority import BusPriorityPolicy
from src.model.policies.competition import RULES
from src.model.policies.conditional import (
    ConditionalBusPriorityPolicy,
    is_eligible,
    opposing_queues_ok,
    queue_too_long,
)
from src.model.types import (
    ApproachState,
    BusApproach,
    BusState,
    LineType,
    PriorityRequest,
    Snapshot,
)

MAIN, SIDE = 0, 3
DETECTION = DetectionParams(detection_eta_s=20.0, v_min_mps=1.0, clearance_margin_s=2.0)
CONDITIONS = ConditionalParams(
    use_delay=True,
    delay_threshold_s=60.0,
    use_queue=True,
    queue_threshold_veh=8,
    use_load=False,
    load_threshold_pax=40,
    competition="delay_x_load",
)
REQUEST = PriorityRequest("J1", "b1", MAIN, eta_s=10.0, clear_time_s=12.0)


def _bus(
    delay_s: float, load_pax: int | None = 40, bus_id: str = "b1", phase: int = MAIN
) -> BusState:
    approach = BusApproach("J1", phase, stop_line_m=100.0, clear_m=100.0)  # ETA 10 s
    return BusState(bus_id, "L1", LineType.BUS, delay_s, load_pax, 10.0, approach)


def _approach(name: str, phase: int, queue: int, capacity: int = 20) -> ApproachState:
    return ApproachState(name, "J1", phase, queue_veh=queue, capacity_veh=capacity)


def _snapshot(*buses: BusState, side_queue: int = 3) -> Snapshot:
    return Snapshot(
        time_s=0.0,
        buses=buses,
        approaches=(
            _approach("J1_main_1", MAIN, 25),  # the bus's own street never counts against it
            _approach("J1_side_1", SIDE, side_queue),
            _approach("J1_side_2", SIDE, 1),
        ),
        vehicle_phases={"J1": frozenset({MAIN, SIDE})},
    )


@pytest.mark.parametrize(
    "queue, capacity, expected",
    [
        (7, 20, False),
        (8, 20, True),  # strict: the queue must be below the threshold
        (6, 7, False),
        (7, 7, True),  # short detector: full means too long, although 7 is below the threshold
    ],
)
def test_queue_is_too_long_from_the_threshold_or_when_the_detector_is_full(
    queue: int, capacity: int, expected: bool
) -> None:
    assert queue_too_long(_approach("A", SIDE, queue, capacity), queue_threshold_veh=8) is expected


@pytest.mark.parametrize("side_queue, expected", [(7, True), (8, False)])
def test_only_queues_of_the_other_phases_count(side_queue: int, expected: bool) -> None:
    assert opposing_queues_ok(REQUEST, _snapshot(side_queue=side_queue), 8) is expected


def test_a_side_street_bus_is_checked_against_the_main_street() -> None:
    from_side = PriorityRequest("J1", "b1", SIDE, eta_s=10.0, clear_time_s=12.0)
    assert opposing_queues_ok(from_side, _snapshot(side_queue=0), 8) is False  # main queues 25


def test_a_phase_with_vehicles_but_no_detector_never_grants_priority() -> None:
    not_monitored = Snapshot(0.0, vehicle_phases={"J1": frozenset({MAIN, SIDE})})
    assert opposing_queues_ok(REQUEST, not_monitored, 8) is False


def test_at_a_mid_block_crossing_there_is_no_queue_to_check() -> None:
    crossing = Snapshot(0.0, vehicle_phases={"J1": frozenset({MAIN})})
    assert opposing_queues_ok(REQUEST, crossing, 8) is True


def _eligible(bus: BusState, side_queue: int = 3, **changes: bool) -> bool:
    conditions = dataclasses.replace(CONDITIONS, **changes)
    return is_eligible(bus, REQUEST, _snapshot(side_queue=side_queue), conditions)


@pytest.mark.parametrize("delay_s, expected", [(90.0, True), (60.0, False), (-5.0, False)])
def test_the_bus_must_be_later_than_the_threshold(delay_s: float, expected: bool) -> None:
    assert _eligible(_bus(delay_s)) is expected


@pytest.mark.parametrize("load_pax, expected", [(50, True), (40, False), (None, False)])
def test_the_load_counts_only_if_its_condition_is_on(load_pax: int | None, expected: bool) -> None:
    assert _eligible(_bus(90.0, load_pax=load_pax), use_load=True) is expected
    assert _eligible(_bus(90.0, load_pax=load_pax)) is True


def test_delay_and_queue_conditions_can_be_switched_off() -> None:
    assert _eligible(_bus(0.0), use_delay=False) is True
    assert _eligible(_bus(90.0), side_queue=12) is False
    assert _eligible(_bus(90.0), side_queue=12, use_queue=False) is True


def _policy(conditions: ConditionalParams = CONDITIONS) -> ConditionalBusPriorityPolicy:
    return ConditionalBusPriorityPolicy(DETECTION, conditions, RULES[conditions.competition])


def test_policy_keeps_only_requests_that_meet_the_conditions() -> None:
    snapshot = _snapshot(_bus(90.0, bus_id="late"), _bus(10.0, bus_id="on_time"))
    (request,) = _policy().decide(snapshot)
    assert (request.bus_id, request.rival) == ("late", None)


def test_policy_compares_a_late_bus_with_a_bus_on_the_side_street() -> None:
    snapshot = _snapshot(_bus(90.0, 10, "late"), _bus(50.0, 80, "on_side", phase=SIDE))
    (request,) = _policy().decide(snapshot)
    assert (request.bus_id, request.rival.rival_id, request.rival.won) == ("late", "on_side", False)


def test_policy_drops_every_request_when_the_side_street_is_congested() -> None:
    snapshot = _snapshot(_bus(90.0), side_queue=12)
    assert _policy().decide(snapshot) == []


def test_infinite_delay_threshold_never_requests() -> None:
    never = dataclasses.replace(CONDITIONS, delay_threshold_s=math.inf)
    assert _policy(never).decide(_snapshot(_bus(1e6))) == []


def test_without_conditions_first_come_makes_the_same_requests_as_s1() -> None:
    open_to_all = dataclasses.replace(
        CONDITIONS, use_delay=False, use_queue=False, competition="first_come"
    )
    rng = random.Random(0)
    asked = 0
    for _ in range(200):
        buses = tuple(
            BusState(
                f"b{number}",
                "L1",
                LineType.BUS,
                rng.uniform(-60.0, 200.0),
                rng.randrange(80),
                speed_mps=10.0,
                approach=BusApproach(
                    rng.choice(("J1", "J2")), rng.choice((MAIN, SIDE)), rng.uniform(0, 300), 300.0
                ),
            )
            for number in range(5)
        )
        s1 = BusPriorityPolicy(DETECTION).decide(Snapshot(0.0, buses))
        s2 = _policy(open_to_all).decide(Snapshot(0.0, buses))
        assert all(r.rival is None or r.rival.won for r in s2)
        s2 = [dataclasses.replace(r, rival=None) for r in s2]
        assert sorted(s2, key=lambda r: r.group_id) == sorted(s1, key=lambda r: r.group_id)
        asked += len(s1)
    assert asked > 100
