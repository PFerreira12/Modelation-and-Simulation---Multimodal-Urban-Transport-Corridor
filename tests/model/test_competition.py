"""Tests of the S2 competition rules (no SUMO needed)."""

from __future__ import annotations

import pytest

from src.model.policies.competition import RULES, Candidate, choose, delay_x_load
from src.model.types import BusState, LineType, PriorityRequest

MAIN, SIDE = 0, 3


def _candidate(
    bus_id: str,
    phase: int,
    *,
    delay_s: float = 60.0,
    load_pax: int | None = 20,
    eta_s: float = 10.0,
    eligible: bool = True,
) -> Candidate:
    bus = BusState(bus_id, "L1", LineType.BUS, delay_s, load_pax)
    request = PriorityRequest("X", bus_id, phase, eta_s=eta_s, clear_time_s=eta_s + 2.0)
    return Candidate(bus, request, eligible)


def _rival(**values: float) -> Candidate:
    """A bus on the other street that does not meet the conditions itself."""
    return _candidate("rival", SIDE, eligible=False, **values)


def test_without_eligible_buses_nobody_asks() -> None:
    assert choose([_rival()], delay_x_load) is None
    assert choose([], delay_x_load) is None


def test_without_a_rival_the_first_eligible_bus_asks() -> None:
    first = _candidate("first", MAIN, eta_s=4.0, delay_s=31.0)
    later = _candidate("later", MAIN, eta_s=18.0, delay_s=200.0)  # same green: no competition
    assert choose([later, first], delay_x_load) == first.request


def test_the_eligible_bus_wins_with_the_higher_score() -> None:
    bus = _candidate("bus", MAIN, delay_s=60.0, load_pax=20)
    request = choose([bus, _rival(delay_s=20.0, load_pax=50, eta_s=2.0)], delay_x_load)
    assert request.bus_id == "bus"
    assert request.rival.rival_id == "rival"
    assert (request.rival.score, request.rival.rival_score) == (1200.0, 1000.0)
    assert request.rival.won is True


def test_a_fuller_rival_wins_even_if_it_does_not_meet_the_conditions() -> None:
    bus = _candidate("bus", MAIN, delay_s=40.0, load_pax=10)
    request = choose([bus, _rival(delay_s=20.0, load_pax=50)], delay_x_load)
    assert request.bus_id == "bus"  # reported, so that the controller can log it
    assert request.rival.won is False


@pytest.mark.parametrize("rival_eta_s, won", [(12.0, True), (8.0, False)])
def test_equal_scores_go_to_the_first_to_arrive(rival_eta_s: float, won: bool) -> None:
    request = choose([_candidate("bus", MAIN), _rival(eta_s=rival_eta_s)], delay_x_load)
    assert request.rival.won is won


def test_when_two_eligible_buses_compete_the_winner_asks() -> None:
    first = _candidate("first", MAIN, eta_s=5.0, delay_s=40.0)
    fuller = _candidate("fuller", SIDE, eta_s=9.0, delay_s=40.0, load_pax=60)
    request = choose([first, fuller], delay_x_load)
    assert (request.bus_id, request.rival.rival_id, request.rival.won) == ("fuller", "first", True)


def test_an_early_rival_scores_zero_and_unknown_loads_count_as_one() -> None:
    early, unknown = _rival(delay_s=-30.0), _candidate("bus", MAIN, delay_s=40.0, load_pax=None)
    assert delay_x_load(early.bus, early.request) == 0.0
    assert delay_x_load(unknown.bus, unknown.request) == 40.0


@pytest.mark.parametrize(
    "rule, won", [("delay_x_load", False), ("delay_only", True), ("first_come", False)]
)
def test_each_rule_by_name(rule: str, won: bool) -> None:
    bus = _candidate("bus", MAIN, delay_s=60.0, load_pax=10, eta_s=9.0)
    other = _rival(delay_s=30.0, load_pax=50, eta_s=5.0)
    assert choose([bus, other], RULES[rule]).rival.won is won


def test_rule_off_ignores_the_rival() -> None:
    bus = _candidate("bus", MAIN, load_pax=1)
    assert choose([bus, _rival(load_pax=80, eta_s=1.0)], RULES["off"]) == bus.request
