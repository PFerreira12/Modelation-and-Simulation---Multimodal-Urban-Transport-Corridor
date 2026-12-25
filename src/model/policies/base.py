"""Interface shared by all signal-control policies."""

from __future__ import annotations

from typing import Protocol

from src.model.types import PriorityRequest, Snapshot


class Policy(Protocol):
    """A signal-control policy.

    Implementations must be pure: the result depends only on the snapshot and the policy's
    fixed parameters. No TraCI calls, no I/O, no hidden state.
    """

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        """Return the priority requests for the current step.

        Args:
            snapshot: Frozen state of the corridor at this step.

        Returns:
            Requests for the traffic-light controllers; empty if no priority is wanted.
        """
        ...
