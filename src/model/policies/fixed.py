"""S0 baseline: fixed traffic lights, no priority."""

from __future__ import annotations

from dataclasses import dataclass

from src.model.types import PriorityRequest, Snapshot


@dataclass(frozen=True)
class FixedPolicy:
    """Never requests priority, so SUMO's static signal programs run untouched.

    Also the verification instrument for the bridge: a run with this policy must reproduce
    a native SUMO run exactly.
    """

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        """Return no requests.

        Args:
            snapshot: Frozen state of the corridor (unused).

        Returns:
            An empty list.
        """
        return []
