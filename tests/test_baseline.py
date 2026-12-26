"""Regression checks for the Boavista reference experiment."""

from pathlib import Path

import pandas as pd
import pytest

from analysis.compare_baseline import compare
from experiments.run_baseline import LEVELS, NO_DELAY, command, plan


def test_baseline_commands():
    jobs = list(plan())
    assert len(set(jobs)) == len(jobs) == 120
    assert sum(job[0] == NO_DELAY for job in jobs) == 30
    for job in jobs:
        args = command(Path("out"), *job)
        assert args[args.index("--label") + 1] == job[0]
        assert "simulation.backend=libsumo" in args
        for level in LEVELS:
            assert (f"demand.{level}.initial_delay_s=off" in args) == (job[0] == NO_DELAY)
        if job[0] == NO_DELAY:
            assert job[1] == "conditional"


@pytest.fixture
def runs():
    return pd.DataFrame([
        dict(label=label, policy=policy, demand=demand, seed=seed,
             network="boavista", end_s=4500, signals_safe=True, bus_trips=1,
             car_trips=1, sumo_version="1.28.0", priorities=0, teleports=int(seed == 2),
             bus_time_loss_s=seed + (5 if policy == "fixed" else 0),
             car_time_loss_s=seed if policy == "fixed" else 0)
        for label, policy, demand, seed in plan()
    ])


def test_comparison_pairs_by_seed_and_uses_t_interval(runs):
    table = compare(runs.sample(frac=1, random_state=8))
    assert len(table) == 12
    s1 = table[table.policy == "bus_priority"].iloc[0]
    assert s1.bus_saved_s == s1.bus_ci95_low_s == s1.bus_ci95_high_s == 5
    assert s1.car_saved_s == 5.5
    assert s1.car_ci95_low_s == pytest.approx(3.3341494)
    assert s1.car_ci95_high_s == pytest.approx(7.6658506)
    assert s1.seeds_with_teleports == 1


@pytest.mark.parametrize("column,value", [
    ("signals_safe", False), ("seed", 2), ("sumo_version", "1.29.0"),
    ("end_s", 1800), ("bus_trips", 0), ("bus_time_loss_s", float("nan")),
])
def test_invalid_runs_rejected(runs, column, value):
    runs.loc[0, column] = value
    with pytest.raises(ValueError):
        compare(runs)
