"""S1: unconditional bus priority, requested whenever a bus approaches a controlled light.

Request rule for each bus (formula and its status in claude/METHODS_AND_SOURCES.md, section 1):

- ``ETA = distance / max(speed, v_min)``; the bus asks only while ``ETA < detection_eta_s``,
  it is not dwelling at a stop, and it has no stop left before the light (it would dwell first
  and waste the green given to it).
- Bus link green but ending before ``ETA + clearance_margin``: green extension of the missing
  seconds.
- Bus link not green (red, yellow, ...): early green.

The policy only requests. The traffic-light controller decides whether the safety envelope
allows it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.model.config import DetectionParams
from src.model.types import BusState, PriorityRequest, RequestKind, SignalState, Snapshot

GREEN_LETTERS = "Gg"


def eta_s(distance_m: float, speed_mps: float, v_min_mps: float) -> float:
    """Estimate the time for a bus to reach the stop line, assuming constant speed.

    Args:
        distance_m: Distance to the stop line (m).
        speed_mps: Current speed (m/s).
        v_min_mps: Speed floor so that a stopped bus gets a finite ETA (m/s).

    Returns:
        Estimated time to the stop line (s).
    """
    return distance_m / max(speed_mps, v_min_mps)


def priority_request(
    bus: BusState, signals: Mapping[str, SignalState], detection: DetectionParams
) -> PriorityRequest | None:
    """Return the request a bus makes at its next controlled light, if any.

    Args:
        bus: State of one bus.
        signals: Current phase of every controlled light, by ID.
        detection: Detection parameters.

    Returns:
        The request, or ``None`` if the bus does not need priority now.
    """
    position = bus.position
    if (
        position is None
        or position.at_stop
        or position.stop_before_tls
        or position.next_tls_id is None
        or position.distance_to_tls_m is None
        or position.link_state is None
    ):
        return None
    eta = eta_s(position.distance_to_tls_m, position.speed_mps, detection.v_min_mps)
    if eta >= detection.detection_eta_s:
        return None
    if position.link_state in GREEN_LETTERS:
        missing_s = eta + detection.clearance_margin_s - signals[position.next_tls_id].remaining_s
        if missing_s <= 0:
            return None  # the current green lasts long enough
        return PriorityRequest(
            position.next_tls_id, bus.bus_id, RequestKind.EXTEND_GREEN, missing_s, eta
        )
    return PriorityRequest(position.next_tls_id, bus.bus_id, RequestKind.EARLY_GREEN, 0.0, eta)


@dataclass(frozen=True)
class BusPriorityPolicy:
    """Request priority for every approaching bus (scenario S1).

    Attributes:
        detection: Detection parameters.
    """

    detection: DetectionParams

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        """Return one request per bus that needs priority now.

        Args:
            snapshot: Frozen state of the corridor.

        Returns:
            Priority requests, in the order of ``snapshot.buses``.
        """
        requests = (
            priority_request(bus, snapshot.signals, self.detection) for bus in snapshot.buses
        )
        return [request for request in requests if request is not None]
