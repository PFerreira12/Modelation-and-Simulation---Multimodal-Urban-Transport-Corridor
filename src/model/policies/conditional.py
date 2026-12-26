"""S2: conditional bus priority (proposal, section 5).

The bus makes the same request as in S1 (``priority_request``), but the request is kept only if

- the bus is late: ``schedule_delay_s > delay_threshold_s``; and
- nobody who would have to wait is queueing too much: on every approach served by another phase
  of the same intersection, the busiest lane queues fewer than ``queue_threshold_veh`` vehicles; and
- optionally, the bus is full enough: ``load_pax > load_threshold_pax`` (off by default).

A detector shorter than the queue threshold can never show a queue that long, so there a full
detector already counts as too long. At a mid-block crossing only pedestrians would wait: there is
no queue to check, and their minimum green is protected by the controller.

Missing information never grants priority: a bus without a known delay (no reference timetable) or
an intersection where vehicles have a green that is not monitored gets no request.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.model.config import ConditionalParams, DetectionParams
from src.model.policies.bus_priority import earliest_per_group, priority_request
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


def bus_qualifies(bus: BusState, conditions: ConditionalParams) -> bool:
    """Whether the bus is late enough and, if that condition is on, full enough.

    Args:
        bus: State of the requesting bus.
        conditions: S2 thresholds.

    Returns:
        True if every condition on the bus holds; an unknown delay or load never does.
    """
    if conditions.load_threshold_pax is not None:
        if bus.load_pax is None or bus.load_pax <= conditions.load_threshold_pax:
            return False
    return bus.schedule_delay_s is not None and bus.schedule_delay_s > conditions.delay_threshold_s


@dataclass(frozen=True)
class ConditionalBusPriorityPolicy:
    """Request priority only for late buses that hold up nobody too much (scenario S2).

    Attributes:
        detection: Detection parameters (same as S1).
        conditions: S2 thresholds.
    """

    detection: DetectionParams
    conditions: ConditionalParams

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        """Return the S1 requests that satisfy the S2 conditions.

        Args:
            snapshot: Frozen state of the corridor.

        Returns:
            At most one priority request per signal group, earliest arrival first.
        """
        requests = []
        for bus in snapshot.buses:
            request = priority_request(bus, self.detection)
            if (
                request is not None
                and bus_qualifies(bus, self.conditions)
                and opposing_queues_ok(request, snapshot, self.conditions.queue_threshold_veh)
            ):
                requests.append(request)
        return earliest_per_group(requests)
