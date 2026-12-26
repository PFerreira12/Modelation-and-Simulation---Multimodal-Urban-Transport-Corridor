"""Tests for the independent signal audit: it must catch every kind of violation."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.model.signal_groups import GroupLight, SignalGroup, build_plan
from src.model.types import SignalPhase
from src.simulation.signal_audit import SignalAudit, audit_group, read_signal_record

DURATIONS = (30.0, 3.0, 2.0, 20.0, 3.0, 2.0)  # 60 s cycle


def _program(*states: str) -> tuple[SignalPhase, ...]:
    return tuple(SignalPhase(s, d) for s, d in zip(states, DURATIONS[: len(states)], strict=True))


# "main": car link 0 and a crossing (link 1) that walks while the side street has green.
PROGRAMS = {
    "main": _program("Gr", "yr", "rr", "rG", "rr", "rr"),
    "side": _program("r", "r", "r", "G", "y", "r"),
}
GROUP = SignalGroup("X", (GroupLight("main", frozenset({1})), GroupLight("side")), {0: 8, 3: 16})
PLAN = build_plan(GROUP, PROGRAMS)

# One full cycle after a first partial green: main 10-40, side 45-65, main from 70 on.
SAFE = {
    "main": [(0, "rr"), (10, "Gr"), (40, "yr"), (43, "rr"), (45, "rG"), (65, "rr"), (70, "Gr")],
    "side": [(0, "r"), (45, "G"), (65, "y"), (68, "r")],
}


def _audit(**changes: list[tuple[float, str]]) -> SignalAudit:
    return audit_group(PLAN, PROGRAMS, SAFE | changes, end_s=80.0)


def test_the_programmed_plan_is_safe() -> None:
    assert _audit() == SignalAudit()
    assert _audit().is_safe


def test_main_and_side_green_together_is_counted_in_seconds() -> None:
    audit = _audit(side=[(0, "r"), (36, "G"), (65, "y"), (68, "r")])
    assert audit.main_side_green_s == 4.0  # 36 to 40
    assert not audit.is_safe


def test_cars_against_a_green_crossing_are_counted_in_seconds() -> None:
    main = [(0, "rr"), (10, "Gr"), (38, "GG"), (40, "yG"), (43, "rG"), (65, "rr"), (70, "Gr")]
    assert _audit(main=main).car_pedestrian_green_s == 2.0


def test_a_pedestrian_green_below_its_minimum_is_counted() -> None:
    audit = _audit(
        main=[(0, "rr"), (10, "Gr"), (40, "yr"), (43, "rr"), (45, "rG"), (60, "rr"), (65, "Gr")],
        side=[(0, "r"), (45, "G"), (60, "y"), (63, "r")],
    )
    assert audit == SignalAudit(short_pedestrian_greens=1)  # 15 s instead of 16 s


def test_a_short_yellow_is_counted_even_if_the_all_red_makes_up_for_it() -> None:
    main = [(0, "rr"), (10, "Gr"), (40, "yr"), (42, "rr"), (45, "rG"), (65, "rr"), (70, "Gr")]
    assert _audit(main=main) == SignalAudit(short_clearances=1)


def test_a_short_all_red_is_counted() -> None:
    main = [(0, "rr"), (10, "Gr"), (41, "yr"), (44, "rr"), (45, "rG"), (65, "rr"), (70, "Gr")]
    assert _audit(main=main) == SignalAudit(short_clearances=1)


@pytest.mark.parametrize("second_green_s, short", [(35.0, 0), (34.0, 1)])
def test_a_walk_window_without_crossing_link_is_measured_between_car_greens(
    second_green_s: float, short: int
) -> None:
    # Mid-block crossing: car green, 3 s yellow, 2 s all-red, 16 s walk, 2 s clearance.
    durations = (30.0, 3.0, 2.0, 16.0, 2.0)
    programs = {"car": tuple(SignalPhase(s, d) for s, d in zip("Gyrrr", durations, strict=True))}
    plan = build_plan(SignalGroup("Y", (GroupLight("car"),), {0: 0, 3: 16}), programs)
    record = {"car": [(0, "r"), (2, "G"), (12, "y"), (15, "r"), (second_green_s, "G")]}
    audit = audit_group(plan, programs, record, end_s=60.0)
    assert audit == SignalAudit(short_pedestrian_greens=short)


def test_record_is_read_per_light(tmp_path: Path) -> None:
    path = tmp_path / "signals.xml"
    path.write_text(
        '<tlsStates><tlsState time="0.00" id="a" programID="0" phase="0" state="G"/>'
        '<tlsState time="4.50" id="a" programID="0" phase="1" state="y"/>'
        '<tlsState time="4.50" id="b" programID="0" phase="1" state="r"/></tlsStates>',
        encoding="utf-8",
    )
    assert read_signal_record(path) == {"a": [(0.0, "G"), (4.5, "y")], "b": [(4.5, "r")]}
