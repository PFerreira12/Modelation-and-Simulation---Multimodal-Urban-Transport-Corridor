"""S2: conditional bus priority (proposal, section 5).

A bus makes the same request as in S1 (``priority_request``), but it is eligible only if

- it is late: ``schedule_delay_s > delay_threshold_s``;
- nobody who would have to wait is queueing too much: on every approach served by another phase
  of the same intersection, the busiest lane queues fewer than ``queue_threshold_veh`` vehicles;
- it is full enough: ``load_pax > load_threshold_pax`` (off by default).

Each condition can be switched off (``use_delay``, ``use_queue``, ``use_load``). An eligible bus
then has to beat the buses that need another phase of the same intersection (``competition.py``).

A detector shorter than the queue threshold can never show a queue that long, so there a full
detector already counts as too long. At a mid-block crossing only pedestrians would wait: there is
no queue to check, and their minimum green is protected by the controller.

Missing information never grants priority: an unknown load, or an intersection where vehicles have
a green that is not monitored, does not meet its condition.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from src.model.config import ConditionalParams, DetectionParams
from src.model.policies.bus_priority import priority_request
from src.model.policies.competition import Candidate, Rule, choose
from src.model.types import ApproachState, BusState, PriorityRequest, Snapshot


def queue_too_long(approach: ApproachState, queue_threshold_veh: float) -> bool:
    """Whether an approach queues too much to make it wait for a bus.

    Args:
        approach: State of the approach.
        queue_threshold_veh: Queue on the busiest lane that is too long (veh).

    Returns:
        True from the threshold on, or when the detector is full if that happens earlier.
    """
    return approach.queue_veh >= min(queue_threshold_veh, approach.capacity_veh)


def opposing_queues_ok(
    request: PriorityRequest, snapshot: Snapshot, queue_threshold_veh: float
) -> bool:
    """Whether every other vehicle phase of the intersection has an acceptable queue.

    Args:
        request: The bus's request; the approaches of its own phase are not checked.
        snapshot: Frozen state of the corridor.
        queue_threshold_veh: Queue on the busiest lane that is too long (veh).

    Returns:
        False if a queue is too long or a phase with vehicles is not monitored. True if the other
        phases serve only pedestrians.
    """
    for phase_index in snapshot.vehicle_phases[request.group_id] - {request.phase_index}:
        waiting = [
            approach
            for approach in snapshot.approaches
            if (approach.group_id, approach.phase_index) == (request.group_id, phase_index)
        ]
        if not waiting or any(queue_too_long(a, queue_threshold_veh) for a in waiting):
            return False
    return True


def is_eligible(
    bus: BusState, request: PriorityRequest, snapshot: Snapshot, conditions: ConditionalParams
) -> bool:
    """Whether a bus meets every condition that is switched on.

    Args:
        bus: State of the requesting bus.
        request: Its request.
        snapshot: Frozen state of the corridor.
        conditions: S2 conditions.

    Returns:
        True if all of them hold; also True if all of them are switched off.
    """
    if conditions.use_delay and bus.schedule_delay_s <= conditions.delay_threshold_s:
        return False
    if conditions.use_load:
        if bus.load_pax is None or bus.load_pax <= conditions.load_threshold_pax:
            return False
    return not conditions.use_queue or opposing_queues_ok(
        request, snapshot, conditions.queue_threshold_veh
    )


@dataclass(frozen=True)
class ConditionalBusPriorityPolicy:
    """Request priority only for buses that meet the conditions and beat their rivals (S2).

    Attributes:
        detection: Detection parameters (same as S1).
        conditions: Conditions a bus has to meet.
        rule: Competition rule, ``None`` to ignore other buses.
    """

    detection: DetectionParams
    conditions: ConditionalParams
    rule: Rule | None

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        """Return one request per signal group where a bus is eligible.

        Args:
            snapshot: Frozen state of the corridor.

        Returns:
            At most one priority request per signal group; one that lost against a rival is
            included so that the controller can log it.
        """
        candidates: dict[str, list[Candidate]] = defaultdict(list)
        for bus in snapshot.buses:
            request = priority_request(bus, self.detection)
            if request is not None:
                eligible = is_eligible(bus, request, snapshot, self.conditions)
                candidates[request.group_id].append(Candidate(bus, request, eligible))
        chosen = (choose(group, self.rule) for group in candidates.values())
        return [request for request in chosen if request is not None]
