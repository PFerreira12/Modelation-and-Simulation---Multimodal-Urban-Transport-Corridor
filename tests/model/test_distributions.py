"""Tests of the random values each bus gets when it enters."""

from __future__ import annotations

from statistics import mean

import pytest

from src.model.distributions import ClippedNormal, Distribution, Uniform, draw

PEAK_DELAY = ClippedNormal(mean=45.0, sd=45.0, min=0.0, max=240.0)


def _delays(distribution: Distribution, *, seed: int = 1, quantity: str = "delay") -> list[float]:
    return [
        draw(distribution, seed=seed, bus_id=f"bus_1.{n}", quantity=quantity) for n in range(5000)
    ]


def test_a_value_depends_only_on_seed_bus_and_quantity() -> None:
    first = _delays(PEAK_DELAY)
    assert _delays(PEAK_DELAY) == first
    assert len(set(first)) > 1000  # buses differ
    assert _delays(PEAK_DELAY, seed=2) != first
    assert _delays(PEAK_DELAY, quantity="load") != first


def test_a_value_is_the_same_in_every_python_process() -> None:
    # Python's own hash() of text changes from process to process; the draw must not use it.
    value = draw(Uniform(0.0, 1.0), seed=1, bus_id="b", quantity="q")
    assert value == pytest.approx(0.09804299062117716)


def test_normal_values_stay_within_the_limits() -> None:
    delays = _delays(PEAK_DELAY)
    assert min(delays) == 0.0
    assert max(delays) <= 240.0
    assert mean(delays) == pytest.approx(48.7, abs=1.5)  # clipping at 0 raises the mean of 45


def test_uniform_and_constant() -> None:
    values = _delays(Uniform(10.0, 20.0))
    assert 10.0 <= min(values) < 10.1 and 19.9 < max(values) <= 20.0
    assert set(_delays(Uniform(30.0, 30.0))) == {30.0}
