"""Tests for signal groups: safety checks at start-up and the phase a bus needs."""

from __future__ import annotations

import pytest

from src.model.signal_groups import (
    Approach,
    GroupLight,
    QueueDetector,
    SignalGroup,
    SignalGroupError,
    build_plan,
    bus_approach,
    check_in_step,
)
from src.model.types import BusApproach, BusPosition, SignalPhase, SignalState, UpcomingLight

DURATIONS = (30.0, 3.0, 2.0, 20.0, 3.0, 2.0)


def _program(letters: str, durations: tuple[float, ...] = DURATIONS) -> tuple[SignalPhase, ...]:
    """A light with one link, one state letter per phase."""
    return tuple(SignalPhase(state, d) for state, d in zip(letters, durations, strict=True))


# A Rotunda-like group: an arm (side), two ring lights (main), and an exit that is never red.
PROGRAMS = {
    "side": _program("rrrGyr"),
    "main1": _program("Gyrrrr"),
    "main2": _program("Gyrrrr"),
    "exit": _program("GGGooo"),
}
GROUP = SignalGroup("X", tuple(GroupLight(tls_id) for tls_id in PROGRAMS), {0: 8.0, 3: 16.0})
PLAN = build_plan(GROUP, PROGRAMS)
PLAN_BY_LIGHT = dict.fromkeys(PROGRAMS, PLAN)


def _position(*lights: tuple[str, float], stop_m: float = float("inf")) -> BusPosition:
    ahead = tuple(UpcomingLight(tls_id, 0, distance_m) for tls_id, distance_m in lights)
    return BusPosition("b1", 10.0, ahead, stop_m)


def test_each_link_is_tied_to_the_phase_that_serves_it() -> None:
    assert PLAN.link_phase == {("side", 0): 3, ("main1", 0): 0, ("main2", 0): 0}
    assert PLAN.cycle_s == 60.0


def test_intergreen_is_the_yellow_and_all_red_between_two_greens() -> None:
    assert PLAN.intergreen_s(0, 3) == 5.0
    assert PLAN.intergreen_s(3, 0) == 5.0


def test_only_the_listed_phases_can_change() -> None:
    assert [index for index in range(6) if PLAN.can_change(index)] == [0, 3]


def test_lights_with_different_durations_are_rejected() -> None:
    programs = PROGRAMS | {"main2": _program("Gyrrrr", (29.0, 3.0, 2.0, 21.0, 3.0, 2.0))}
    with pytest.raises(SignalGroupError, match="different phase durations"):
        build_plan(GROUP, programs)


def test_a_green_programmed_below_the_pedestrian_minimum_is_rejected() -> None:
    with pytest.raises(SignalGroupError, match="below the pedestrian minimum"):
        build_plan(SignalGroup("X", GROUP.lights, {0: 8.0, 3: 21.0}), PROGRAMS)


@pytest.mark.parametrize("letters", ["GyrGyr", "rrGrrr"])
def test_a_link_green_in_two_phases_or_in_a_fixed_phase_is_rejected(letters: str) -> None:
    with pytest.raises(SignalGroupError, match="expected exactly one"):
        build_plan(GROUP, PROGRAMS | {"side": _program(letters)})


def test_a_mid_block_crossing_has_one_vehicle_phase_and_no_approach_in_the_other() -> None:
    programs = {"cars": tuple(SignalPhase(s, d) for s, d in zip(("Gr", "yr", "rG"), (30, 3, 20)))}
    lights = (GroupLight("cars", crossing_links=frozenset({1})),)
    assert build_plan(SignalGroup("C", lights, {0: 0, 2: 16}), programs).vehicle_phases == {0}
    detector = QueueDetector("d", ("a_1",), start_m=0.0, length_m=50.0)
    wrong = SignalGroup("C", lights, {0: 0, 2: 16}, (Approach("C_side_1", 2, (detector,)),))
    with pytest.raises(SignalGroupError, match="serves no vehicles"):
        build_plan(wrong, programs)


def test_lights_that_are_not_in_step_are_rejected() -> None:
    states = {tls_id: SignalState(tls_id, 0, 5.0, 25.0) for tls_id in PROGRAMS}
    check_in_step([GROUP], states)
    states["main2"] = SignalState("main2", 0, 4.0, 26.0)
    with pytest.raises(SignalGroupError, match="not in step"):
        check_in_step([GROUP], states)


def test_consecutive_lights_with_the_same_phase_form_one_approach() -> None:
    position = _position(("main1", 50.0), ("main2", 80.0), ("exit", 90.0), ("elsewhere", 200.0))
    assert bus_approach(position, PLAN_BY_LIGHT) == BusApproach("X", 0, 50.0, 80.0)


def test_a_bus_that_needs_both_phases_gets_one_approach_at_a_time() -> None:
    entering = _position(("side", 10.0), ("main1", 40.0), ("main2", 60.0))
    assert bus_approach(entering, PLAN_BY_LIGHT) == BusApproach("X", 3, 10.0, 10.0)
    in_the_ring = _position(("main1", 25.0), ("main2", 45.0))
    assert bus_approach(in_the_ring, PLAN_BY_LIGHT) == BusApproach("X", 0, 25.0, 45.0)


def test_never_red_and_uncontrolled_lights_are_ignored() -> None:
    assert bus_approach(_position(("exit", 5.0), ("elsewhere", 30.0)), PLAN_BY_LIGHT) is None
    past_the_exit = _position(("exit", 5.0), ("main1", 30.0))
    assert bus_approach(past_the_exit, PLAN_BY_LIGHT) == BusApproach("X", 0, 30.0, 30.0)


@pytest.mark.parametrize(
    "stop_m, expected",
    [
        (0.0, None),  # dwelling now
        (30.0, None),  # stop before the group
        (50.0, None),  # stop exactly at the first stop line: the bus dwells there first
        (70.0, BusApproach("X", 0, 50.0, 50.0)),  # stop between the two lights
        (100.0, BusApproach("X", 0, 50.0, 80.0)),  # stop after the group
    ],
)
def test_lights_behind_the_next_bus_stop_do_not_count(
    stop_m: float, expected: BusApproach | None
) -> None:
    position = _position(("main1", 50.0), ("main2", 80.0), stop_m=stop_m)
    assert bus_approach(position, PLAN_BY_LIGHT) == expected
