"""S2: conditional bus priority (proposal, section 5).

The bus makes the same request as in S1 (``priority_request``), but the request is kept only if

- the bus is late: ``schedule_delay_s > delay_threshold_s``; and
- the cross street is not congested: the longest queue on the light's monitored cross-street
  approaches is ``< queue_threshold_veh``; and
- optionally, the bus is full enough: ``load_pax > load_threshold_pax`` (off by default).

Missing information never grants priority: a bus without a known delay (no reference
timetable) or a light without monitored cross-street approaches gets no request.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.model.config import ConditionalParams, DetectionParams
from src.model.policies.bus_priority import priority_request
from src.model.types import ApproachRole, BusState, PriorityRequest, Snapshot


def longest_cross_queue_veh(snapshot: Snapshot) -> dict[str, int]:
    """Return, per traffic light, the longest queue on its monitored cross-street approaches.

    Args:
        snapshot: Frozen state of the corridor.

    Returns:
        Light ID -> longest cross-street queue (veh); lights without cross approaches are absent.
    """
    longest: dict[str, int] = {}
    for approach in snapshot.approaches:
        if approach.role is ApproachRole.CROSS:
            longest[approach.tls_id] = max(longest.get(approach.tls_id, 0), approach.queue_veh)
    return longest


def conditions_met(
    bus: BusState, cross_queue_veh: int | None, conditions: ConditionalParams
) -> bool:
    """Decide whether S2 keeps a bus's priority request.

    Args:
        bus: State of the requesting bus.
        cross_queue_veh: Longest cross-street queue at the requested light, ``None`` if unknown.
        conditions: S2 thresholds.

    Returns:
        True if every condition holds.
    """
    if bus.schedule_delay_s is None or cross_queue_veh is None:
        return False
    if conditions.load_threshold_pax is not None:
        if bus.load_pax is None or bus.load_pax <= conditions.load_threshold_pax:
            return False
    return (
        bus.schedule_delay_s > conditions.delay_threshold_s
        and cross_queue_veh < conditions.queue_threshold_veh
    )


@dataclass(frozen=True)
class ConditionalBusPriorityPolicy:
    """Request priority only for late buses at uncongested lights (scenario S2).

    Attributes:
        detection: Detection parameters (same as S1).
        conditions: S2 thresholds.
    """

    detection: DetectionParams
    conditions: ConditionalParams

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        """Return the S1 requests whose bus and light satisfy the S2 conditions.

        Args:
            snapshot: Frozen state of the corridor.

        Returns:
            Priority requests, in the order of ``snapshot.buses``.
        """
        cross_queues = longest_cross_queue_veh(snapshot)
        requests = []
        for bus in snapshot.buses:
            request = priority_request(bus, snapshot.signals, self.detection)
            if request is not None and conditions_met(
                bus, cross_queues.get(request.tls_id), self.conditions
            ):
                requests.append(request)
        return requests
