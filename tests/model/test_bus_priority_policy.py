"""Tests for the S1 request rule (no SUMO needed)."""

from __future__ import annotations

import pytest

from src.model.config import DetectionParams
from src.model.policies.bus_priority import BusPriorityPolicy, eta_s, priority_request
from src.model.types import (
    BusPosition,
    BusState,
    LineType,
    RequestKind,
    SignalState,
    Snapshot,
)

DETECTION = DetectionParams(detection_eta_s=20.0, v_min_mps=1.0, clearance_margin_s=2.0)
SIGNALS = {"J1": SignalState("J1", phase_index=0, spent_s=30.0, remaining_s=5.0)}


def _bus(
    *,
    distance_m: float = 100.0,
    speed_mps: float = 10.0,
    link_state: str = "G",
    at_stop: bool = False,
    stop_before_tls: bool = False,
) -> BusState:
    position = BusPosition(
        "b1", speed_mps, at_stop, "J1", 0, distance_m, link_state, stop_before_tls=stop_before_tls
    )
    return BusState("b1", "L1", LineType.BUS, None, 40, position)


def test_eta_is_distance_over_speed_with_a_floor_for_stopped_buses() -> None:
    assert eta_s(100.0, 10.0, v_min_mps=1.0) == 10.0
    assert eta_s(100.0, 0.0, v_min_mps=1.0) == 100.0


def test_far_bus_does_not_request() -> None:
    assert priority_request(_bus(distance_m=300.0), SIGNALS, DETECTION) is None  # ETA 30 s


def test_green_that_outlasts_the_bus_needs_no_request() -> None:
    signals = {"J1": SignalState("J1", 0, 10.0, remaining_s=30.0)}
    assert priority_request(_bus(), signals, DETECTION) is None  # ETA 10 + 2 < 30


def test_green_ending_too_early_asks_for_the_missing_seconds() -> None:
    request = priority_request(_bus(), SIGNALS, DETECTION)
    assert request is not None
    assert request.kind is RequestKind.EXTEND_GREEN
    assert request.extension_s == pytest.approx(10.0 + 2.0 - 5.0)
    assert request.eta_s == pytest.approx(10.0)


@pytest.mark.parametrize("link_state", ["r", "y", "u"])
def test_bus_facing_a_non_green_link_asks_for_early_green(link_state: str) -> None:
    request = priority_request(_bus(link_state=link_state), SIGNALS, DETECTION)
    assert request is not None
    assert request.kind is RequestKind.EARLY_GREEN
    assert request.extension_s == 0.0


def test_dwelling_bus_or_bus_with_a_stop_ahead_does_not_request() -> None:
    assert priority_request(_bus(at_stop=True), SIGNALS, DETECTION) is None
    assert priority_request(_bus(stop_before_tls=True), SIGNALS, DETECTION) is None


def test_bus_without_controlled_light_ahead_does_not_request() -> None:
    bus = BusState("b1", "L1", LineType.BUS, None, 40, BusPosition("b1", 10.0, False))
    assert priority_request(bus, SIGNALS, DETECTION) is None
    not_observed_yet = BusState("b2", "L1", LineType.BUS, None, 40)
    assert priority_request(not_observed_yet, SIGNALS, DETECTION) is None


def test_policy_returns_one_request_per_bus_in_need() -> None:
    snapshot = Snapshot(time_s=0.0, buses=(_bus(), _bus(distance_m=500.0)), signals=SIGNALS)
    (request,) = BusPriorityPolicy(DETECTION).decide(snapshot)
    assert request.bus_id == "b1"


def test_zero_detection_horizon_never_requests() -> None:
    silent = DetectionParams(detection_eta_s=0.0, v_min_mps=1.0, clearance_margin_s=2.0)
    snapshot = Snapshot(time_s=0.0, buses=(_bus(distance_m=1.0),), signals=SIGNALS)
    assert BusPriorityPolicy(silent).decide(snapshot) == []
