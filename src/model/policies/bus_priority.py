"""S1: unconditional bus priority, requested whenever a bus approaches a signal group.

Request rule for each bus (formula and its status in claude/METHODS_AND_SOURCES.md, section 1):

- ``ETA = distance / max(speed, v_min)``; the bus asks only while ``ETA < detection_eta_s`` and it
  has no stop left before the light (it would dwell first and waste the green given to it).
- The bus needs its phase until it has passed the last light served by that phase, plus
  ``clearance_margin_s``.

If several buses approach the same group, only the earliest arrival is requested. A later bus can
therefore never cut the green that an earlier bus is about to use.

The policy only requests. The group's controller chooses between green extension and early green,
and decides whether the safety envelope allows it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from src.model.config import DetectionParams
from src.model.types import BusState, PriorityRequest, Snapshot


def eta_s(distance_m: float, speed_mps: float, v_min_mps: float) -> float:
    """Estimate the time for a bus to cover a distance, assuming constant speed.

    Args:
        distance_m: Distance to the stop line (m).
        speed_mps: Current speed (m/s).
        v_min_mps: Speed floor so that a stopped bus gets a finite ETA (m/s).

    Returns:
        Estimated time to the stop line (s).
    """
    return distance_m / max(speed_mps, v_min_mps)


def priority_request(bus: BusState, detection: DetectionParams) -> PriorityRequest | None:
    """Return the request a bus makes at the signal group ahead of it, if any.

    Args:
        bus: State of one bus.
        detection: Detection parameters.

    Returns:
        The request, or ``None`` if no controlled group is within the detection time.
    """
    approach = bus.approach
    if approach is None:
        return None
    eta = eta_s(approach.stop_line_m, bus.speed_mps, detection.v_min_mps)
    if eta >= detection.detection_eta_s:
        return None
    return PriorityRequest(
        group_id=approach.group_id,
        bus_id=bus.bus_id,
        phase_index=approach.phase_index,
        eta_s=eta,
        clear_time_s=eta_s(approach.clear_m, bus.speed_mps, detection.v_min_mps)
        + detection.clearance_margin_s,
    )


def earliest_per_group(requests: Iterable[PriorityRequest]) -> list[PriorityRequest]:
    """Keep, for each signal group, the request of the bus that arrives first.

    Args:
        requests: Requests for any number of groups.

    Returns:
        One request per group; equal arrival times are settled by bus ID, so runs are repeatable.
    """
    first: dict[str, PriorityRequest] = {}
    for request in sorted(requests, key=lambda r: (r.eta_s, r.bus_id)):
        first.setdefault(request.group_id, request)
    return list(first.values())


@dataclass(frozen=True)
class BusPriorityPolicy:
    """Request priority for every approaching bus, earliest arrival first (scenario S1).

    Attributes:
        detection: Detection parameters.
    """

    detection: DetectionParams

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        """Return the request of the first bus to arrive at each group.

        Args:
            snapshot: Frozen state of the corridor.

        Returns:
            At most one priority request per signal group.
        """
        requests = (priority_request(bus, self.detection) for bus in snapshot.buses)
        return earliest_per_group(request for request in requests if request is not None)
