"""Tests for the safety envelope of the traffic-light controller (no SUMO needed)."""

from __future__ import annotations

import dataclasses

import mesa
import pytest

from src.model.agents.tls_controller import TlsController
from src.model.config import SafetyParams
from src.model.types import (
    BusPosition,
    BusState,
    LineType,
    PolicyEvent,
    PriorityRequest,
    RequestKind,
    SignalPhase,
    SignalState,
    Snapshot,
)

# Two-phase program like the toy corridor: links 0-1 main (bus), links 2-3 cross street.
PROGRAM = (
    SignalPhase("GGrr", 42.0),
    SignalPhase("yyrr", 3.0),
    SignalPhase("rrGG", 42.0),
    SignalPhase("rryy", 3.0),
)
SAFETY = SafetyParams(
    min_green_s=10.0,
    max_extension_s=10.0,
    max_cross_red_s=90.0,
    lockout_s=60.0,
    cycle_recovery=False,  # envelope rules are tested one at a time; recovery has own tests
)


def _controller(
    cross_green_at_s: float = 95.0, safety: SafetyParams = SAFETY
) -> TlsController:
    """Controller whose cross-street phase was last green at ``cross_green_at_s``."""
    controller = TlsController(mesa.Model(rng=1), tls_id="J1", program=PROGRAM, safety=safety)
    controller.enforce([], _snapshot(cross_green_at_s, 2, 0.0, 42.0))
    return controller


def _bus(bus_id: str = "b1", next_tls: str | None = "J1") -> BusState:
    position = BusPosition(bus_id, 10.0, False, next_tls, 0, 50.0, "G")
    return BusState(bus_id, "L1", LineType.BUS, 12.0, 40, position)


def _snapshot(time_s: float, phase: int, spent_s: float, remaining_s: float, *buses: BusState):
    return Snapshot(
        time_s=time_s,
        buses=buses or (_bus(),),
        signals={"J1": SignalState("J1", phase, spent_s, remaining_s)},
    )


def _extend(seconds: float, bus_id: str = "b1") -> PriorityRequest:
    return PriorityRequest("J1", bus_id, RequestKind.EXTEND_GREEN, seconds, eta_s=5.0)


def _early(bus_id: str = "b1") -> PriorityRequest:
    return PriorityRequest("J1", bus_id, RequestKind.EARLY_GREEN, 0.0, eta_s=5.0)


def test_extension_within_limits_is_granted_exactly() -> None:
    commands, (record,) = _controller().enforce([_extend(6.0)], _snapshot(100, 0, 38, 4))
    assert [c.remaining_s for c in commands] == [10.0]
    assert record.event == PolicyEvent.GRANTED.value
    assert record.extension_s == 6.0
    assert (record.schedule_delay_s, record.load_pax, record.line_type) == (12.0, 40, "bus")


def test_extension_is_clipped_to_max_extension() -> None:
    commands, (record,) = _controller().enforce([_extend(25.0)], _snapshot(100, 0, 38, 4))
    assert [c.remaining_s for c in commands] == [14.0]
    assert (record.event, record.reason) == ("clipped", "max_extension")


def test_extension_is_clipped_so_the_cross_street_never_waits_longer_than_allowed() -> None:
    controller = _controller(cross_green_at_s=0.0)
    # At t=80 the cross street has waited 80 s; with 4 s left it may get at most 6 s more.
    commands, (record,) = controller.enforce([_extend(9.0)], _snapshot(80, 0, 35, 4))
    assert [c.remaining_s for c in commands] == [10.0]
    assert (record.event, record.reason) == ("clipped", "max_cross_red")


def test_extension_is_denied_when_the_cross_street_budget_is_used_up() -> None:
    controller = _controller(cross_green_at_s=0.0)
    commands, (record,) = controller.enforce([_extend(5.0)], _snapshot(88, 0, 40, 4))
    assert commands == []
    assert (record.event, record.reason) == ("denied", "max_cross_red")


def test_yellow_and_all_red_phases_are_never_modified() -> None:
    commands, (record,) = _controller().enforce([_early()], _snapshot(100, 1, 1, 2))
    assert commands == []
    assert (record.event, record.reason) == ("denied", "transition")


def test_early_green_ends_the_cross_phase_when_its_minimum_is_served() -> None:
    commands, (record,) = _controller().enforce([_early()], _snapshot(100, 2, 15, 27))
    assert [c.remaining_s for c in commands] == [0.0]
    assert (record.event, record.extension_s) == ("granted", -27.0)


def test_early_green_never_cuts_below_min_green() -> None:
    commands, (record,) = _controller().enforce([_early()], _snapshot(100, 2, 4, 38))
    assert [c.remaining_s for c in commands] == [6.0]
    assert (record.event, record.reason) == ("clipped", "min_green")


def test_early_green_without_gain_is_denied() -> None:
    commands, (record,) = _controller().enforce([_early()], _snapshot(100, 2, 4, 5))
    assert commands == []
    assert (record.event, record.reason) == ("denied", "min_green")


def test_lockout_blocks_a_new_activation_until_it_expires() -> None:
    controller = _controller()
    controller.enforce([_extend(3.0)], _snapshot(100, 0, 38, 4, _bus("b1")))
    leave = _snapshot(105, 0, 43, 2, _bus("b1", next_tls=None), _bus("b2"))
    controller.enforce([], leave)  # b1 checks out
    _, (denied,) = controller.enforce([_extend(3.0, "b2")], _snapshot(140, 0, 30, 4, _bus("b2")))
    assert (denied.event, denied.reason) == ("denied", "lockout")
    commands, (granted,) = controller.enforce(
        [_extend(3.0, "b2")], _snapshot(161, 0, 30, 4, _bus("b2"))
    )
    assert granted.event == "granted" and commands
    assert controller.activations == 2


def test_second_bus_is_denied_while_a_priority_is_active() -> None:
    controller = _controller()
    snapshot = _snapshot(100, 0, 38, 4, _bus("b1"), _bus("b2"))
    commands, records = controller.enforce([_extend(3.0, "b1"), _extend(3.0, "b2")], snapshot)
    assert len(commands) == 1
    assert [(r.bus_id, r.event, r.reason) for r in records] == [
        ("b1", "granted", ""),
        ("b2", "denied", "busy"),
    ]


def test_check_out_gives_back_unused_extension() -> None:
    controller = _controller()
    controller.enforce([_extend(8.0)], _snapshot(100, 0, 38, 4))  # phase would end at 104
    commands, (record,) = controller.enforce([], _snapshot(102, 0, 40, 10, _bus(next_tls="J2")))
    assert [c.remaining_s for c in commands] == [2.0]
    assert (record.event, record.reason) == ("ended", "checked_out")


def test_check_out_after_the_original_end_ends_the_green_now() -> None:
    controller = _controller()
    controller.enforce([_extend(8.0)], _snapshot(100, 0, 38, 4))
    commands, _ = controller.enforce([], _snapshot(107, 0, 45, 5, _bus(next_tls="J2")))
    assert [c.remaining_s for c in commands] == [0.0]


def test_early_green_priority_ends_when_the_phase_changes() -> None:
    controller = _controller()
    controller.enforce([_early()], _snapshot(100, 2, 15, 27))
    commands, (record,) = controller.enforce([], _snapshot(100.5, 3, 0, 3))
    assert commands == []
    assert (record.event, record.reason) == ("ended", "phase_ended")


def test_repeated_identical_decisions_are_logged_once() -> None:
    controller = _controller()
    _, first = controller.enforce([_early()], _snapshot(100, 1, 1, 2))
    _, second = controller.enforce([_early()], _snapshot(100.5, 1, 1.5, 1.5))
    assert len(first) == 1 and second == []


@pytest.mark.parametrize("phase, expected", [(0, True), (1, False), (2, True), (3, False)])
def test_only_phases_with_green_and_no_yellow_count_as_green(phase: int, expected: bool) -> None:
    assert PROGRAM[phase].is_green is expected


RECOVERY = dataclasses.replace(SAFETY, cycle_recovery=True)


def test_recovery_shortens_the_next_green_after_an_extension() -> None:
    controller = _controller(safety=RECOVERY)
    controller.enforce([_extend(6.0)], _snapshot(100, 0, 38, 4))  # ends at 110 instead of 104
    assert controller.drift_s == 6.0
    controller.enforce([], _snapshot(109, 0, 47, 1, _bus(next_tls="J2")))  # give back 1 s
    assert controller.drift_s == 5.0
    assert controller.enforce([], _snapshot(109.5, 1, 0, 3))[0] == []  # yellow is never touched
    commands, (record,) = controller.enforce([], _snapshot(112.5, 2, 0, 42))
    assert [c.remaining_s for c in commands] == [37.0]
    assert (record.event, record.extension_s) == ("recovery", -5.0)
    assert controller.drift_s == 0.0


def test_recovery_lengthens_greens_after_an_early_green_within_max_extension() -> None:
    controller = _controller(safety=RECOVERY)
    controller.enforce([_early()], _snapshot(100, 2, 15, 27))  # cross green ends 27 s early
    assert controller.drift_s == -27.0
    controller.enforce([], _snapshot(100.5, 3, 0, 3))
    commands, _ = controller.enforce([], _snapshot(103.5, 0, 0, 42))
    assert [c.remaining_s for c in commands] == [52.0]  # +10 s (max extension)
    assert controller.drift_s == -17.0


def test_recovery_never_cuts_a_green_below_min_green() -> None:
    controller = _controller(safety=RECOVERY)
    controller.drift_s = 40.0
    commands, _ = controller.enforce([], _snapshot(200, 0, 0, 42))
    assert [c.remaining_s for c in commands] == [10.0]
    assert controller.drift_s == 8.0


def test_no_recovery_when_switched_off() -> None:
    controller = _controller()
    controller.drift_s = 12.0
    assert controller.enforce([], _snapshot(200, 0, 0, 42))[0] == []


def test_recovery_waits_until_the_active_priority_has_ended() -> None:
    controller = _controller(safety=RECOVERY)
    controller.drift_s = 5.0
    controller.enforce([_early()], _snapshot(100, 2, 15, 27))  # same phase: no recovery yet
    # The phase changes while the early green is still logged as active: it ends first, then
    # recovery runs at the start of the next green.
    controller.enforce([], _snapshot(100.5, 3, 0, 3))
    commands, records = controller.enforce([], _snapshot(103.5, 0, 0, 42))
    assert [r.event for r in records] == ["recovery"]
    assert commands


def test_millisecond_drift_is_not_worth_a_recovery() -> None:
    controller = _controller(safety=RECOVERY)
    controller.drift_s = 0.05  # numerical noise from reading nextSwitch - now
    assert controller.enforce([], _snapshot(200, 0, 0, 42)) == ([], [])
