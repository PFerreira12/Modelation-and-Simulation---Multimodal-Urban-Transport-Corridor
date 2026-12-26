"""Random values that each bus gets when it enters: initial delay and passengers on board.

A value depends only on the run seed, the bus ID and the name of the quantity. It is therefore the
same under every policy, and switching one quantity off does not change the other.
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Uniform:
    """Any value from ``min`` to ``max`` is equally likely (a constant if they are equal)."""

    min: float
    max: float

    def sample(self, rng: random.Random) -> float:
        """Draw one value."""
        return rng.uniform(self.min, self.max)


@dataclass(frozen=True)
class ClippedNormal:
    """Normal distribution whose values outside ``min``-``max`` are moved to the nearest limit.

    ``mean`` and ``sd`` describe the distribution before clipping.
    """

    mean: float
    sd: float
    min: float
    max: float

    def sample(self, rng: random.Random) -> float:
        """Draw one value."""
        return min(max(rng.gauss(self.mean, self.sd), self.min), self.max)


Distribution = Uniform | ClippedNormal


def draw(distribution: Distribution, *, seed: int, bus_id: str, quantity: str) -> float:
    """Draw the value of one quantity for one bus.

    Args:
        distribution: Distribution of the quantity.
        seed: Run seed.
        bus_id: SUMO vehicle ID.
        quantity: Name of the quantity; each name has its own random stream.

    Returns:
        The value, always the same for the same arguments.
    """
    return distribution.sample(random.Random(f"{seed}/{quantity}/{bus_id}"))
