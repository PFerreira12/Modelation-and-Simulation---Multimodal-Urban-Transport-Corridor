"""Tests for the safety envelope of the signal-group controller (no SUMO needed)."""

from __future__ import annotations

import dataclasses

import mesa
import pytest

from src.model.agents.tls_controller import TlsController
from src.model.config import SafetyParams
from src.model.signal_groups import GroupLight, SignalGroup, build_plan
from src.model.types import (
    BusApproach,
    BusState,
    LineType,
    PolicyEvent,
    PriorityRequest,
    RivalComparison,
    SignalPhase,
    SignalState,
    Snapshot,
)

MAIN, SIDE = 0, 2
# One intersection made of two lights, 90 s cycle: phase 0 main road, phase 2 side street.
PROGRAMS = {
    "main": tuple(SignalPhase(s, d) for s, d in (("G", 42), ("y", 3), ("r", 42), ("r", 3))),
    "side": tuple(SignalPhase(s, d) for s, d in (("r", 42), ("r", 3), ("G", 42), ("y", 3))),
}
SAFETY = SafetyParams(
    min_green_s=10.0,
    max_extension_s=10.0,
    max_cross_red_s=90.0,
    lockout_s=60.0,
    cycle_recovery=False,  # envelope rules are tested one at a time; recovery has own tests
)
RECOVERY = dataclasses.replace(SAFETY, cycle_recovery=True)


def _controller(
    side_green_at_s: float = 95.0,
    safety: SafetyParams = SAFETY,
    pedestrian_minimum_s: float = 0.0,
) -> TlsController:
    """Controller whose side-street phase was last green at ``side_green_at_s``."""
    group = SignalGroup(
        "X1", (GroupLight("main"), GroupLight("side")), {MAIN: 0.0, SIDE: pedestrian_minimum_s}
    )
    controller = TlsController(
        mesa.Model(rng=1), plan=build_plan(group, PROGRAMS), safety=safety, step_length_s=0.5
    )
    controller.enforce(None, _snapshot(side_green_at_s, SIDE, 0.0, 42.0))
    return controller


def _bus(bus_id: str = "b1", *, phase: int = MAIN, passed: bool = False) -> BusState:
    approach = None if passed else BusApproach("X1", phase, stop_line_m=50.0, clear_m=60.0)
    return BusState(bus_id, "L1", LineType.BUS, 12.0, 40, speed_mps=10.0, approach=approach)


def _snapshot(time_s: float, phase: int, spent_s: float, remaining_s: float, *buses: BusState):
    return Snapshot(
        time_s=time_s,
        buses=buses or (_bus(),),
        signals={"X1": SignalState("main", phase, spent_s, remaining_s)},
    )


def _needs(phase: int, clear_time_s: float = 8.0, bus_id: str = "b1") -> PriorityRequest:
    """A bus that needs a phase for the next ``clear_time_s`` seconds."""
    return PriorityRequest("X1", bus_id, phase, eta_s=5.0, clear_time_s=clear_time_s)


def _remaining(commands) -> float:
    """The commanded remaining time, after checking that every light got the same command."""
    assert {command.tls_id for command in commands} == {"main", "side"}
    (remaining_s,) = {command.remaining_s for command in commands}
    return remaining_s


def test_every_command_goes_to_all_lights_of_the_group() -> None:
    commands, _ = _controller().enforce(_needs(MAIN, 10.0), _snapshot(100, MAIN, 38, 4))
    assert [(c.tls_id, c.remaining_s) for c in commands] == [("main", 10.0), ("side", 10.0)]


def test_extension_lasts_until_the_bus_is_through() -> None:
    commands, (record,) = _controller().enforce(_needs(MAIN, 10.0), _snapshot(100, MAIN, 38, 4))
    assert _remaining(commands) == 10.0
    assert (record.event, record.request_kind) == ("granted", "extend_green")
    assert record.extension_s == 6.0
    assert (record.group_id, record.schedule_delay_s, record.load_pax) == ("X1", 12.0, 40)


def test_extension_is_rounded_up_to_whole_simulation_steps() -> None:
    controller = _controller()
    commands, _ = controller.enforce(_needs(MAIN, 6.1), _snapshot(100, MAIN, 38, 4))
    assert _remaining(commands) == 6.5
    assert controller.drift_s == 2.5  # SUMO would switch at 6.5 s anyway: count it


def test_green_that_outlasts_the_bus_needs_nothing() -> None:
    assert _controller().enforce(_needs(MAIN, 8.0), _snapshot(100, MAIN, 12, 30)) == ([], [])


def test_extension_that_cannot_get_the_bus_through_is_refused() -> None:
    commands, (record,) = _controller().enforce(_needs(MAIN, 15.0), _snapshot(100, MAIN, 38, 4))
    assert commands == []  # 11 s missing, 10 s allowed
    assert (record.event, record.reason) == ("denied", "too_late")


@pytest.mark.parametrize("clear_time_s, granted", [(7.0, True), (7.5, False)])
def test_red_limit_counts_the_yellow_and_all_red_that_follow(
    clear_time_s: float, granted: bool
) -> None:
    controller = _controller(side_green_at_s=0.0)
    # At t=80 the side street has been red for 80 s. With 7 s more green and 3 s of yellow it
    # turns green after exactly 90 s.
    commands, (record,) = controller.enforce(
        _needs(MAIN, clear_time_s), _snapshot(80, MAIN, 38, 4)
    )
    assert bool(commands) is granted
    assert record.reason == ("" if granted else "max_cross_red")


def _with_rival(rival_id: str, won: bool) -> PriorityRequest:
    comparison = RivalComparison(rival_id, score=480.0, rival_score=500.0, won=won)
    return dataclasses.replace(_needs(MAIN, 10.0), rival=comparison)


def test_a_request_that_lost_against_a_rival_is_logged_but_never_served() -> None:
    controller = _controller()
    commands, (record,) = controller.enforce(_with_rival("b2", False), _snapshot(100, MAIN, 38, 4))
    assert commands == []
    assert controller.activations == 0
    assert (record.event, record.reason, record.competition) == ("denied", "rival", "lost")
    assert (record.rival_id, record.score, record.rival_score) == ("b2", 480.0, 500.0)
    # The same rival is logged once, another one again.
    snapshot = _snapshot(100.5, MAIN, 38.5, 3.5)
    assert controller.enforce(_with_rival("b2", False), snapshot) == ([], [])
    _, (record,) = controller.enforce(_with_rival("b3", False), snapshot)
    assert record.rival_id == "b3"


def test_a_request_that_beat_its_rival_is_served_like_any_other() -> None:
    commands, (record,) = _controller().enforce(
        _with_rival("b2", True), _snapshot(100, MAIN, 38, 4)
    )
    assert _remaining(commands) == 10.0
    assert (record.event, record.rival_id, record.competition) == ("granted", "b2", "won")


def test_yellow_and_all_red_phases_are_never_modified() -> None:
    commands, (record,) = _controller().enforce(_needs(MAIN), _snapshot(100, 1, 1, 2))
    assert commands == []
    assert (record.event, record.reason) == ("denied", "transition")


def test_early_green_ends_the_other_phase_when_its_minimum_is_served() -> None:
    commands, (record,) = _controller().enforce(_needs(MAIN), _snapshot(100, SIDE, 15, 27))
    assert _remaining(commands) == 0.0
    assert (record.event, record.request_kind) == ("granted", "early_green")
    assert record.extension_s == -27.0


def test_early_green_never_cuts_below_the_vehicle_minimum() -> None:
    commands, (record,) = _controller().enforce(_needs(MAIN), _snapshot(100, SIDE, 4, 38))
    assert _remaining(commands) == 6.0
    assert (record.event, record.reason) == ("clipped", "min_green")


def test_early_green_never_cuts_below_the_pedestrian_minimum() -> None:
    controller = _controller(pedestrian_minimum_s=25.0)
    commands, _ = controller.enforce(_needs(MAIN), _snapshot(100, SIDE, 15, 27))
    assert _remaining(commands) == 10.0


def test_early_green_without_gain_is_denied() -> None:
    commands, (record,) = _controller().enforce(_needs(MAIN), _snapshot(100, SIDE, 4, 5))
    assert commands == []
    assert (record.event, record.reason) == ("denied", "min_green")


def test_lockout_blocks_a_new_activation_until_it_expires() -> None:
    controller = _controller()
    controller.enforce(_needs(MAIN), _snapshot(100, MAIN, 38, 4))
    controller.enforce(None, _snapshot(105, MAIN, 43, 2, _bus(passed=True), _bus("b2")))
    late = _snapshot(140, MAIN, 30, 4, _bus("b2"))
    _, (denied,) = controller.enforce(_needs(MAIN, bus_id="b2"), late)
    assert (denied.event, denied.reason) == ("denied", "lockout")
    commands, (granted,) = controller.enforce(
        _needs(MAIN, bus_id="b2"), _snapshot(161, MAIN, 30, 4, _bus("b2"))
    )
    assert granted.event == "granted" and commands
    assert controller.activations == 2


def test_another_bus_is_denied_while_a_priority_is_active() -> None:
    controller = _controller()
    both = (_bus("b1"), _bus("b2", phase=SIDE))
    controller.enforce(_needs(MAIN, bus_id="b1"), _snapshot(100, MAIN, 38, 4, *both))
    commands, (record,) = controller.enforce(
        _needs(SIDE, bus_id="b2"), _snapshot(100.5, MAIN, 38.5, 7.5, *both)
    )
    assert commands == []
    assert (record.bus_id, record.event, record.reason) == ("b2", "denied", "busy")


def test_check_out_gives_back_unused_extension() -> None:
    controller = _controller()
    controller.enforce(_needs(MAIN, 12.0), _snapshot(100, MAIN, 38, 4))  # would end at 104
    commands, (record,) = controller.enforce(None, _snapshot(102, MAIN, 40, 10, _bus(passed=True)))
    assert _remaining(commands) == 2.0
    assert (record.event, record.reason) == ("ended", "checked_out")


def test_check_out_after_the_original_end_ends_the_green_now() -> None:
    controller = _controller()
    controller.enforce(_needs(MAIN, 12.0), _snapshot(100, MAIN, 38, 4))
    commands, _ = controller.enforce(None, _snapshot(107, MAIN, 45, 5, _bus(passed=True)))
    assert _remaining(commands) == 0.0


def test_priority_is_kept_while_the_bus_is_between_two_lights_of_the_group() -> None:
    controller = _controller()
    controller.enforce(_needs(MAIN, 12.0), _snapshot(100, MAIN, 38, 4))
    assert controller.enforce(None, _snapshot(105, MAIN, 43, 7, _bus())) == ([], [])


def test_priority_ends_when_the_bus_next_needs_the_other_phase_of_the_same_group() -> None:
    controller = _controller()
    controller.enforce(_needs(MAIN, 12.0), _snapshot(100, MAIN, 38, 4))
    turned = _snapshot(105, MAIN, 43, 7, _bus(phase=SIDE))
    commands, (record,) = controller.enforce(None, turned)
    assert _remaining(commands) == 0.0
    assert record.reason == "checked_out"


def test_early_green_priority_ends_when_the_phase_changes() -> None:
    controller = _controller()
    controller.enforce(_needs(MAIN), _snapshot(100, SIDE, 15, 27))
    commands, (record,) = controller.enforce(None, _snapshot(100.5, 3, 0, 3))
    assert commands == []
    assert (record.event, record.reason) == ("ended", "phase_ended")


def test_repeated_identical_decisions_are_logged_once() -> None:
    controller = _controller()
    _, first = controller.enforce(_needs(MAIN), _snapshot(100, 1, 1, 2))
    _, second = controller.enforce(_needs(MAIN), _snapshot(100.5, 1, 1.5, 1.5))
    assert [record.event for record in first] == [PolicyEvent.DENIED.value]
    assert second == []


def test_recovery_shortens_the_next_green_after_an_extension() -> None:
    controller = _controller(safety=RECOVERY)
    controller.enforce(_needs(MAIN, 10.0), _snapshot(100, MAIN, 38, 4))  # ends at 110, not 104
    assert controller.drift_s == 6.0
    controller.enforce(None, _snapshot(109, MAIN, 47, 1, _bus(passed=True)))  # gives back 1 s
    assert controller.drift_s == 5.0
    assert controller.enforce(None, _snapshot(109.5, 1, 0, 3))[0] == []  # yellow is never touched
    commands, (record,) = controller.enforce(None, _snapshot(112.5, SIDE, 0, 42))
    assert _remaining(commands) == 37.0
    assert (record.event, record.extension_s) == ("recovery", -5.0)
    assert controller.drift_s == 0.0


def test_recovery_lengthens_greens_after_an_early_green_within_max_extension() -> None:
    controller = _controller(safety=RECOVERY)
    controller.enforce(_needs(MAIN), _snapshot(100, SIDE, 15, 27))  # side green ends 27 s early
    assert controller.drift_s == -27.0
    controller.enforce(None, _snapshot(100.5, 3, 0, 3))
    commands, _ = controller.enforce(None, _snapshot(103.5, MAIN, 0, 42))
    assert _remaining(commands) == 52.0  # +10 s (max extension)
    assert controller.drift_s == -17.0


def test_drift_is_counted_modulo_the_cycle() -> None:
    controller = _controller()
    controller.drift_s = -30.0
    controller.enforce(_needs(MAIN), _snapshot(100, SIDE, 15, 27))
    # 57 s early in a 90 s cycle is the same as 33 s late, which is quicker to recover.
    assert controller.drift_s == 33.0


def test_recovery_never_cuts_a_green_below_its_minimums() -> None:
    controller = _controller(safety=RECOVERY)
    controller.drift_s = 40.0
    commands, _ = controller.enforce(None, _snapshot(200, MAIN, 0, 42))
    assert _remaining(commands) == 10.0
    assert controller.drift_s == 8.0
    with_pedestrians = _controller(safety=RECOVERY, pedestrian_minimum_s=25.0)
    with_pedestrians.enforce(None, _snapshot(199, 1, 2, 1))
    with_pedestrians.drift_s = 40.0
    commands, _ = with_pedestrians.enforce(None, _snapshot(200, SIDE, 0, 42))
    assert _remaining(commands) == 25.0


def test_no_recovery_when_switched_off() -> None:
    controller = _controller()
    controller.drift_s = 12.0
    assert controller.enforce(None, _snapshot(200, MAIN, 0, 42))[0] == []


def test_recovery_waits_until_the_active_priority_has_ended() -> None:
    controller = _controller(safety=RECOVERY)
    controller.drift_s = 5.0
    controller.enforce(_needs(MAIN), _snapshot(100, SIDE, 15, 27))  # same phase: no recovery yet
    # The phase changes while the early green is still logged as active: it ends first, then
    # recovery runs at the start of the next green.
    controller.enforce(None, _snapshot(100.5, 3, 0, 3))
    commands, records = controller.enforce(None, _snapshot(103.5, MAIN, 0, 42))
    assert [record.event for record in records] == ["recovery"]
    assert commands


def test_millisecond_drift_is_not_worth_a_recovery() -> None:
    controller = _controller(safety=RECOVERY)
    controller.drift_s = 0.05  # numerical noise from reading nextSwitch - now
    assert controller.enforce(None, _snapshot(200, MAIN, 0, 42)) == ([], [])
