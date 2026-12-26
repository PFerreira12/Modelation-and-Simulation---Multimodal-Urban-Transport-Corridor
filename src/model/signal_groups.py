"""Signal groups: traffic lights that work as one intersection.

In Gabriel's network every light sits on a single approach, so one intersection is a *group* of
lights whose programs share the same offset and phase durations. All lights of a group must
always receive the same command; otherwise the main road and the side street could be green
together. In the toy corridor each group has one light.

A group lists the phases that may be changed (``min_green_s``). Every other phase is a yellow or
all-red and always runs as programmed. Which phase serves a bus is read from the program of the
light in front of it, link by link: exit lights stay green in several phases, so the state
letters of a whole group say nothing about who has green.

A group also lists its monitored approaches: where the queue waiting for each phase is measured.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property

from src.model.types import BusApproach, BusPosition, SignalPhase, SignalState

_GREEN = "Gg"
_RED = "r"
_TIME_EPS_S = 1e-3
_DISTANCE_EPS_M = 0.1


class SignalGroupError(ValueError):
    """Raised when a group's lights cannot be controlled safely as one intersection."""


@dataclass(frozen=True)
class GroupLight:
    """One traffic light of a group.

    Attributes:
        tls_id: SUMO traffic light ID.
        crossing_links: Link indices that are pedestrian crossings; all others are vehicle links.
    """

    tls_id: str
    crossing_links: frozenset[int] = frozenset()


@dataclass(frozen=True)
class QueueDetector:
    """One lane-area detector, from ``start_m`` on its first lane to the stop line.

    Attributes:
        detector_id: SUMO detector ID.
        lanes: Consecutive lane IDs from upstream to the stop line.
        start_m: Start of the detector on the first lane (m).
        length_m: Length of the lanes covered, without the inside of junctions (m).
    """

    detector_id: str
    lanes: tuple[str, ...]
    start_m: float
    length_m: float


@dataclass(frozen=True)
class Approach:
    """Monitored lanes that lead to one light and get green in the same phase.

    Attributes:
        approach_id: Unique name, for example ``"G17_side_1"``.
        phase_index: Phase that gives green to the approach.
        detectors: One detector per lane.
    """

    approach_id: str
    phase_index: int
    detectors: tuple[QueueDetector, ...]

    def capacity_veh(self, vehicle_spacing_m: float) -> int:
        """Number of queued vehicles that fit on the shortest detector.

        Args:
            vehicle_spacing_m: Road length taken by one queued car, gap included (m).
        """
        return min(int(detector.length_m / vehicle_spacing_m) for detector in self.detectors)


@dataclass(frozen=True)
class SignalGroup:
    """Lights controlled together as one intersection.

    Attributes:
        group_id: Name of the group, for example ``"G17"``.
        lights: Member lights.
        min_green_s: Phases that may be changed -> shortest green allowed for pedestrians (s),
            0 if no pedestrian walks in that phase.
        approaches: Monitored approaches of the group.
    """

    group_id: str
    lights: tuple[GroupLight, ...]
    min_green_s: Mapping[int, float]
    approaches: tuple[Approach, ...] = ()


@dataclass(frozen=True)
class GroupPlan:
    """A group together with the signal program its lights are running.

    Attributes:
        group: The group.
        durations_s: Programmed duration of each phase (s), the same for every light.
        link_phase: ``(light ID, link index)`` -> phase that gives it green. Links that are
            never red are absent, because they never stop a bus.
    """

    group: SignalGroup
    durations_s: tuple[float, ...]
    link_phase: Mapping[tuple[str, int], int]

    @cached_property
    def cycle_s(self) -> float:
        """Programmed cycle length (s)."""
        return sum(self.durations_s)

    @cached_property
    def vehicle_phases(self) -> frozenset[int]:
        """Phases in which vehicles have green; in the others only pedestrians cross."""
        crossings = {(li.tls_id, link) for li in self.group.lights for link in li.crossing_links}
        return frozenset(phase for key, phase in self.link_phase.items() if key not in crossings)

    def can_change(self, phase_index: int) -> bool:
        """True for a green phase; yellow and all-red phases must never be changed."""
        return phase_index in self.group.min_green_s

    def intergreen_s(self, from_phase: int, to_phase: int) -> float:
        """Yellow and all-red time between the end of one phase and the start of another (s)."""
        total, index = 0.0, (from_phase + 1) % len(self.durations_s)
        while index != to_phase:
            total += self.durations_s[index]
            index = (index + 1) % len(self.durations_s)
        return total


def build_plan(group: SignalGroup, programs: Mapping[str, Sequence[SignalPhase]]) -> GroupPlan:
    """Combine a group with the running programs of its lights and check that it is safe.

    Args:
        group: The group.
        programs: Program of every light, by light ID.

    Returns:
        The plan used by the group's controller.

    Raises:
        SignalGroupError: If the lights have different phase durations, a green is programmed
            shorter than its pedestrian minimum, a link is not green in exactly one of the
            phases that may be changed, or a monitored approach is tied to a phase without
            vehicles.
    """
    durations = {tuple(p.duration_s for p in programs[light.tls_id]) for light in group.lights}
    if len(durations) != 1:
        raise SignalGroupError(f"{group.group_id}: lights have different phase durations.")
    (durations_s,) = durations
    for phase_index, minimum_s in group.min_green_s.items():
        if not 0 <= phase_index < len(durations_s):
            raise SignalGroupError(f"{group.group_id}: the program has no phase {phase_index}.")
        if durations_s[phase_index] < minimum_s:
            raise SignalGroupError(
                f"{group.group_id}: phase {phase_index} lasts {durations_s[phase_index]:g} s, "
                f"below the pedestrian minimum of {minimum_s:g} s."
            )
    link_phase = {}
    for light in group.lights:
        states = [phase.state for phase in programs[light.tls_id]]
        for link_index in range(len(states[0])):
            letters = [state[link_index] for state in states]
            if _RED not in letters:
                continue
            green = [index for index, letter in enumerate(letters) if letter in _GREEN]
            if len(green) != 1 or green[0] not in group.min_green_s:
                raise SignalGroupError(
                    f"{group.group_id}: link {link_index} of light {light.tls_id} is green in "
                    f"phases {green}; expected exactly one of {sorted(group.min_green_s)}."
                )
            link_phase[light.tls_id, link_index] = green[0]
    plan = GroupPlan(group, durations_s, link_phase)
    for approach in group.approaches:
        if approach.phase_index not in plan.vehicle_phases:
            raise SignalGroupError(
                f"{approach.approach_id}: phase {approach.phase_index} serves no vehicles."
            )
    return plan


def check_in_step(groups: Iterable[SignalGroup], states: Mapping[str, SignalState]) -> None:
    """Check that all lights of each group are in the same phase and switch at the same time.

    Args:
        groups: Controlled groups.
        states: Current state of every light, by light ID.

    Raises:
        SignalGroupError: If two lights of a group differ.
    """
    for group in groups:
        first, *others = (states[light.tls_id] for light in group.lights)
        for other in others:
            if (
                other.phase_index != first.phase_index
                or abs(other.remaining_s - first.remaining_s) > _TIME_EPS_S
            ):
                raise SignalGroupError(
                    f"{group.group_id}: lights {first.tls_id} and {other.tls_id} are not in step."
                )


def bus_approach(
    position: BusPosition, plan_by_light: Mapping[str, GroupPlan]
) -> BusApproach | None:
    """Find the group and phase a bus needs next.

    Lights outside the controlled groups and links that are never red are ignored. Consecutive
    lights of one group count together while the same phase serves them. Some buses need both
    phases of a group one after the other (for example an arm entering the Rotunda, then the
    ring): they get one approach at a time.

    Args:
        position: Lights ahead of the bus and distance to its next stop.
        plan_by_light: Plan of the group each controlled light belongs to.

    Returns:
        The approach, or ``None`` if no controlled light can stop the bus before its next stop.
    """
    key: tuple[str, int] | None = None
    first_m = last_m = 0.0
    for light in position.lights:
        if light.distance_m > position.distance_to_stop_m - _DISTANCE_EPS_M:
            break  # the bus dwells at a stop before this light
        plan = plan_by_light.get(light.tls_id)
        phase = None if plan is None else plan.link_phase.get((light.tls_id, light.link_index))
        if phase is None:
            continue
        if key is None:
            key, first_m = (plan.group.group_id, phase), light.distance_m
        elif key != (plan.group.group_id, phase):
            break
        last_m = light.distance_m
    return None if key is None else BusApproach(*key, first_m, last_m)
