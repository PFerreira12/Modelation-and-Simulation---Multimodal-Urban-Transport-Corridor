"""Competition rules of S2: who wins when two buses need opposite greens at one intersection.

A rule is a small pure function that gives a bus a score. The higher score wins; equal scores go
to the bus that arrives first. The rule is chosen by name in ``config/scenarios.yaml``
(``conditional.competition``); ``off`` ignores the other buses.

To add a rule, write a function with the same arguments, add it to ``RULES`` and use its name in
the YAML. A rule only decides which bus asks for priority. The signal controller still applies
every safety limit, so no rule can make the signals unsafe.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from src.model.types import BusState, PriorityRequest, RivalComparison

Rule = Callable[[BusState, PriorityRequest], float]


def delay_x_load(bus: BusState, request: PriorityRequest) -> float:
    """Delay (s) times passengers; an early bus scores 0. Without loads, only the delay counts."""
    return delay_only(bus, request) * (1 if bus.load_pax is None else bus.load_pax)


def delay_only(bus: BusState, request: PriorityRequest) -> float:
    """Delay (s); an early bus scores 0."""
    return max(bus.schedule_delay_s, 0.0)


def first_come(bus: BusState, request: PriorityRequest) -> float:
    """The sooner the bus arrives, the higher the score (minus its arrival time in s)."""
    return -request.eta_s


RULES: dict[str, Rule | None] = {
    "delay_x_load": delay_x_load,
    "delay_only": delay_only,
    "first_come": first_come,
    "off": None,
}


@dataclass(frozen=True)
class Candidate:
    """A bus within the detection time of an intersection.

    Attributes:
        bus: State of the bus.
        request: The priority request it would make.
        eligible: Whether it meets the S2 conditions. Other buses can only be rivals.
    """

    bus: BusState
    request: PriorityRequest
    eligible: bool


def choose(candidates: Sequence[Candidate], rule: Rule | None) -> PriorityRequest | None:
    """Pick the request of one intersection.

    Each eligible bus is compared with the best bus, late or not, that needs another phase. Buses
    that need the same phase do not compete, because the same green serves them.

    Args:
        candidates: Buses within the detection time of one intersection.
        rule: Competition rule, ``None`` to ignore the other buses.

    Returns:
        The request of the first eligible bus to arrive that has no rival or beats it. If every
        eligible bus loses, the first one's request marked as lost, which the controller only
        logs. ``None`` without eligible buses.
    """

    def arrival(candidate: Candidate) -> tuple[float, str]:
        return candidate.request.eta_s, candidate.bus.bus_id

    def rank(candidate: Candidate) -> tuple[float, float, str]:  # the lowest rank wins
        return -rule(candidate.bus, candidate.request), *arrival(candidate)

    first_lost = None
    for candidate in sorted((c for c in candidates if c.eligible), key=arrival):
        phase_index = candidate.request.phase_index
        rivals = [c for c in candidates if c.request.phase_index != phase_index]
        if rule is None or not rivals:
            return candidate.request
        rival = min(rivals, key=rank)
        comparison = RivalComparison(
            rival_id=rival.bus.bus_id,
            score=rule(candidate.bus, candidate.request),
            rival_score=rule(rival.bus, rival.request),
            won=rank(candidate) < rank(rival),
        )
        request = dataclasses.replace(candidate.request, rival=comparison)
        if comparison.won:
            return request
        first_lost = first_lost or request
    return first_lost
