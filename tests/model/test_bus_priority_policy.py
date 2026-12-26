"""Tests for the S1 request rule (no SUMO needed)."""

from __future__ import annotations

import pytest

from src.model.config import DetectionParams
from src.model.policies.bus_priority import BusPriorityPolicy, eta_s, priority_request
from src.model.types import BusApproach, BusState, LineType, Snapshot

DETECTION = DetectionParams(detection_eta_s=20.0, v_min_mps=1.0, clearance_margin_s=2.0)


def _bus(
    bus_id: str = "b1", *, group: str = "G1", phase: int = 0, distance_m: float = 100.0
) -> BusState:
    approach = BusApproach(group, phase, stop_line_m=distance_m, clear_m=distance_m + 30.0)
    return BusState(bus_id, "L1", LineType.BUS, None, 40, speed_mps=10.0, approach=approach)


def test_eta_is_distance_over_speed_with_a_floor_for_stopped_buses() -> None:
    assert eta_s(100.0, 10.0, v_min_mps=1.0) == 10.0
    assert eta_s(100.0, 0.0, v_min_mps=1.0) == 100.0


def test_far_bus_does_not_request() -> None:
    assert priority_request(_bus(distance_m=300.0), DETECTION) is None  # ETA 30 s


def test_request_covers_the_time_until_the_last_light_plus_the_margin() -> None:
    request = priority_request(_bus(phase=3), DETECTION)
    assert request is not None
    assert (request.group_id, request.phase_index) == ("G1", 3)
    assert request.eta_s == pytest.approx(10.0)
    assert request.clear_time_s == pytest.approx(13.0 + 2.0)


def test_bus_without_a_group_ahead_does_not_request() -> None:
    assert priority_request(BusState("b1", "L1", LineType.BUS, None, 40), DETECTION) is None


def test_earliest_arrival_at_each_group_is_served_first() -> None:
    buses = (
        _bus("late", phase=3, distance_m=150.0),
        _bus("first", phase=0, distance_m=50.0),
        _bus("other", group="G2", distance_m=180.0),
        _bus("far", group="G3", distance_m=500.0),
    )
    requests = BusPriorityPolicy(DETECTION).decide(Snapshot(time_s=0.0, buses=buses))
    assert {request.group_id: request.bus_id for request in requests} == {
        "G1": "first",
        "G2": "other",
    }


def test_equal_arrival_times_are_settled_by_bus_id() -> None:
    policy = BusPriorityPolicy(DETECTION)
    for buses in ((_bus("a"), _bus("b", phase=3)), (_bus("b", phase=3), _bus("a"))):
        (request,) = policy.decide(Snapshot(time_s=0.0, buses=buses))
        assert request.bus_id == "a"


def test_zero_detection_horizon_never_requests() -> None:
    silent = DetectionParams(detection_eta_s=0.0, v_min_mps=1.0, clearance_margin_s=2.0)
    snapshot = Snapshot(time_s=0.0, buses=(_bus(distance_m=1.0),))
    assert BusPriorityPolicy(silent).decide(snapshot) == []
