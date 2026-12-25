"""Tests for the S2 conditions (no SUMO needed)."""

from __future__ import annotations

import math

import pytest

from src.model.config import ConditionalParams, DetectionParams
from src.model.policies.conditional import (
    ConditionalBusPriorityPolicy,
    conditions_met,
    longest_cross_queue_veh,
)
from src.model.types import (
    ApproachRole,
    ApproachState,
    BusPosition,
    BusState,
    LineType,
    SignalState,
    Snapshot,
)

DETECTION = DetectionParams(detection_eta_s=20.0, v_min_mps=1.0, clearance_margin_s=2.0)
CONDITIONS = ConditionalParams(
    delay_threshold_s=60.0, queue_threshold_veh=10, load_threshold_pax=None
)


def _bus(delay_s: float | None, load_pax: int | None = 40, bus_id: str = "b1") -> BusState:
    position = BusPosition(bus_id, 10.0, False, "J1", 0, 100.0, "r")  # ETA 10 s, red: early green
    return BusState(bus_id, "L1", LineType.BUS, delay_s, load_pax, position)


def _snapshot(*buses: BusState, cross_queue: int = 3) -> Snapshot:
    return Snapshot(
        time_s=0.0,
        buses=buses,
        approaches=(
            ApproachState("J1_EB", "J1", ApproachRole.MAIN, 25),  # main queues never count
            ApproachState("J1_SB", "J1", ApproachRole.CROSS, cross_queue),
            ApproachState("J1_NB", "J1", ApproachRole.CROSS, 1),
        ),
        signals={"J1": SignalState("J1", 2, 20.0, 22.0)},
    )


def test_longest_cross_queue_ignores_main_approaches() -> None:
    assert longest_cross_queue_veh(_snapshot(cross_queue=7)) == {"J1": 7}


@pytest.mark.parametrize(
    "delay_s, cross_queue, expected",
    [
        (90.0, 3, True),  # late and cross street fine
        (30.0, 3, False),  # on time enough
        (60.0, 3, False),  # threshold is strict: delay must exceed it
        (90.0, 10, False),  # cross street congested (strict: queue must be below)
        (None, 3, False),  # delay unknown (no timetable)
        (90.0, None, False),  # no cross street monitored at this light
    ],
)
def test_delay_and_cross_queue_conditions(
    delay_s: float | None, cross_queue: int | None, expected: bool
) -> None:
    assert conditions_met(_bus(delay_s), cross_queue, CONDITIONS) is expected


@pytest.mark.parametrize("load_pax, expected", [(50, True), (30, False), (None, False)])
def test_optional_load_condition(load_pax: int | None, expected: bool) -> None:
    with_load = ConditionalParams(60.0, 10, load_threshold_pax=40)
    assert conditions_met(_bus(90.0, load_pax=load_pax), 3, with_load) is expected


def test_policy_keeps_only_requests_that_meet_the_conditions() -> None:
    snapshot = _snapshot(_bus(90.0, bus_id="late"), _bus(10.0, bus_id="on_time"))
    (request,) = ConditionalBusPriorityPolicy(DETECTION, CONDITIONS).decide(snapshot)
    assert request.bus_id == "late"


def test_policy_drops_every_request_when_the_cross_street_is_congested() -> None:
    snapshot = _snapshot(_bus(90.0), cross_queue=12)
    assert ConditionalBusPriorityPolicy(DETECTION, CONDITIONS).decide(snapshot) == []


def test_infinite_delay_threshold_never_requests() -> None:
    never = ConditionalParams(math.inf, 10, None)
    assert ConditionalBusPriorityPolicy(DETECTION, never).decide(_snapshot(_bus(1e6))) == []
