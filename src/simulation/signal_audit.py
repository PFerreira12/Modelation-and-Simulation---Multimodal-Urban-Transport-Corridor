"""Independent safety check of the signals after a run.

SUMO records every change of every controlled light (``SaveTLSSwitchStates``). This module reads
that record and checks, for each signal group, what drivers and pedestrians really saw. It knows
nothing about the controllers' decisions, so it can catch their mistakes. Four things are counted
and all four must be zero:

- ``main_side_green_s``: vehicle links served by different phases green together (s);
- ``car_pedestrian_green_s``: a vehicle link green together with a pedestrian crossing served by
  another phase (s);
- ``short_pedestrian_greens``: greens or walk windows shorter than the pedestrian minimum;
- ``short_clearances``: yellow or all-red periods shorter than programmed.

Many mid-block crossings have no pedestrian link in the network. Their walk window is then
measured as the time between two car greens, minus yellow and all-red.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from src.model.signal_groups import GroupPlan
from src.model.types import SignalPhase

SIGNAL_RECORD_ADDITIONAL_FILE = "signals.add.xml"
SIGNAL_RECORD_FILE = "signals.xml"

_GREEN = "Gg"
_YELLOW = "yY"
_TIME_EPS_S = 0.01  # SUMO writes times with two decimals


@dataclass(frozen=True)
class SignalAudit:
    """Safety violations found in one run; see the module docstring."""

    main_side_green_s: float = 0.0
    car_pedestrian_green_s: float = 0.0
    short_pedestrian_greens: int = 0
    short_clearances: int = 0

    @property
    def is_safe(self) -> bool:
        """True if no violation was found."""
        return self == SignalAudit()

    def __add__(self, other: SignalAudit) -> SignalAudit:
        return SignalAudit(
            self.main_side_green_s + other.main_side_green_s,
            self.car_pedestrian_green_s + other.car_pedestrian_green_s,
            self.short_pedestrian_greens + other.short_pedestrian_greens,
            self.short_clearances + other.short_clearances,
        )


def write_signal_record_request(path: Path, tls_ids: Iterable[str], output_file: Path) -> None:
    """Write the SUMO additional file that makes SUMO record the changes of some lights.

    Args:
        path: Additional file to write.
        tls_ids: Lights to record.
        output_file: File SUMO will write.
    """
    root = ET.Element("additional")
    for tls_id in tls_ids:
        ET.SubElement(
            root, "timedEvent", type="SaveTLSSwitchStates", source=tls_id, dest=str(output_file)
        )
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="UTF-8", xml_declaration=True)


def read_signal_record(path: Path) -> dict[str, list[tuple[float, str]]]:
    """Read SUMO's record of signal changes.

    Args:
        path: File written by SUMO.

    Returns:
        Light ID -> ``(time in s, new state string)`` in time order.
    """
    changes: dict[str, list[tuple[float, str]]] = {}
    for element in ET.parse(path).getroot().iter("tlsState"):
        changes.setdefault(element.get("id", ""), []).append(
            (float(element.get("time", "")), element.get("state", ""))
        )
    return changes


def audit_group(
    plan: GroupPlan,
    programs: Mapping[str, Sequence[SignalPhase]],
    changes: Mapping[str, Sequence[tuple[float, str]]],
    end_s: float,
) -> SignalAudit:
    """Check the recorded signals of one group.

    Args:
        plan: The group and its programmed phases.
        programs: Program of every light, by light ID.
        changes: Recorded signal changes, by light ID.
        end_s: Time at which the recording stopped (s).

    Returns:
        The violations of this group.
    """
    main_side_s = car_pedestrian_s = 0.0
    greens: dict[int, list[list[float]]] = {}  # phase -> [start, end] of each green
    for start_s, stop_s, cars, pedestrians in _segments(plan, changes, end_s):
        if len(cars) > 1:
            main_side_s += stop_s - start_s
        if any(car != pedestrian for car in cars for pedestrian in pedestrians):
            car_pedestrian_s += stop_s - start_s
        for phase in cars | pedestrians:
            intervals = greens.setdefault(phase, [])
            if intervals and intervals[-1][1] == start_s:
                intervals[-1][1] = stop_s
            else:
                intervals.append([start_s, stop_s])

    minimum_s = plan.group.min_green_s
    ordered = sorted((start, stop, phase) for phase in greens for start, stop in greens[phase])
    short_greens = sum(
        stop - start < minimum_s[phase] - _TIME_EPS_S
        for start, stop, phase in ordered
        if start > 0 and stop < end_s  # the first and last green are only partly recorded
    )
    short_clearances = _short_yellows(plan, programs, changes, end_s)
    for (_, stop, phase), (next_start, _, next_phase) in pairwise(ordered):
        needed_s, hides_walk = _shortest_gap(plan, phase, next_phase)
        if next_start - stop < needed_s - _TIME_EPS_S:
            short_greens += hides_walk
            short_clearances += not hides_walk
    return SignalAudit(main_side_s, car_pedestrian_s, short_greens, short_clearances)


def audit_signals(
    record_file: Path,
    plans: Iterable[GroupPlan],
    programs: Mapping[str, Sequence[SignalPhase]],
    end_s: float,
) -> SignalAudit:
    """Check the recorded signals of all controlled groups.

    Args:
        record_file: File written by SUMO.
        plans: Controlled groups.
        programs: Program of every light, by light ID.
        end_s: Time at which the run stopped (s).

    Returns:
        The violations summed over the groups.
    """
    changes = read_signal_record(record_file)
    return sum((audit_group(plan, programs, changes, end_s) for plan in plans), SignalAudit())


def _segments(
    plan: GroupPlan, changes: Mapping[str, Sequence[tuple[float, str]]], end_s: float
) -> Iterable[tuple[float, float, set[int], set[int]]]:
    """Yield ``(start, end, phases with green cars, phases with green pedestrians)``."""
    crossings = {(li.tls_id, link) for li in plan.group.lights for link in li.crossing_links}
    events = sorted(
        (time_s, light.tls_id, state)
        for light in plan.group.lights
        for time_s, state in changes[light.tls_id]
    )
    times = sorted({time_s for time_s, _, _ in events} | {end_s})
    states: dict[str, str] = {}
    pending = iter(events)
    event = next(pending, None)
    for start_s, stop_s in pairwise(times):
        while event is not None and event[0] <= start_s:
            states[event[1]] = event[2]
            event = next(pending, None)
        green = {
            (tls_id, link): phase
            for (tls_id, link), phase in plan.link_phase.items()
            if states[tls_id][link] in _GREEN
        }
        yield (
            start_s,
            stop_s,
            {phase for link, phase in green.items() if link not in crossings},
            {phase for link, phase in green.items() if link in crossings},
        )


def _shortest_gap(plan: GroupPlan, phase: int, next_phase: int) -> tuple[float, bool]:
    """Shortest allowed time between two greens, and whether a walk window is hidden in it."""
    total_s, hides_walk = 0.0, False
    index = (phase + 1) % len(plan.durations_s)
    while index != next_phase:
        if plan.can_change(index):
            total_s += plan.group.min_green_s[index]
            hides_walk = True
        else:
            total_s += plan.durations_s[index]
        index = (index + 1) % len(plan.durations_s)
    return total_s, hides_walk


def _short_yellows(
    plan: GroupPlan,
    programs: Mapping[str, Sequence[SignalPhase]],
    changes: Mapping[str, Sequence[tuple[float, str]]],
    end_s: float,
) -> int:
    """Count yellow periods shorter than programmed, once per light."""
    short = 0
    for light in plan.group.lights:
        programmed_s = min(
            (p.duration_s for p in programs[light.tls_id] if _has_yellow(p.state)), default=0.0
        )
        record = [*changes[light.tls_id], (end_s, "")]
        short += sum(
            _has_yellow(state) and stop - start < programmed_s - _TIME_EPS_S
            for (start, state), (stop, _) in pairwise(record)
            if start > 0 and stop < end_s
        )
    return short


def _has_yellow(state: str) -> bool:
    return any(letter in _YELLOW for letter in state)
