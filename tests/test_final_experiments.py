from pathlib import Path

import pandas as pd
import pytest

from analysis import combinations, queues
from analysis.factorial import METRICS
from experiments import run_combinations, run_queues
from src.model.config import load_scenario_config


def scenario(args):
    return load_scenario_config(overrides=[args[i+1] for i, flag in enumerate(args) if flag == "--set"])


def test_queue_plan_preserves_delay_condition():
    jobs = list(run_queues.plan())
    assert len(set(jobs)) == len(jobs) == 180
    for job in jobs[:6]:
        scale, queue, delay = run_queues.SETUPS[job[0]]
        config = scenario(run_queues.queue_command(Path("out"), *job))
        assert config.conditional.use_delay
        assert config.conditional.use_queue == queue
        assert config.demand["peak"].car_scale == scale
        assert (config.demand["peak"].initial_delay_s is not None) == delay


def test_combinations_use_unseen_seeds():
    jobs = list(run_combinations.plan())
    assert len(set(jobs)) == len(jobs) == 210
    assert {job[-1] for job in jobs} == set(range(31, 61))
    for job in jobs[:7]:
        policy, interval, threshold = run_combinations.SETUPS[job[0]]
        config = scenario(run_combinations.combined_command(Path("out"), *job))
        assert (job[1], config.safety.lockout_s, config.conditional.delay_threshold_s) == (
            policy, interval, threshold)


def sample(labels, seeds):
    return pd.DataFrame([dict(setup=k, seed=s, car_scale=.5, teleports=int(s == 4),
                              **dict.fromkeys(METRICS, v + s))
                         for k, v in labels.items() for s in seeds]).sample(frac=1, random_state=1)


def test_queue_interaction_and_pairing():
    frame = sample(dict(S0=20, S1=10, A=12, B=8, C=13, D=11), range(1, 31))
    table = queues.compare(frame)
    inter = table.query("base == 'A-B'").iloc[0]
    assert inter["mean"] == inter.lower == inter.upper == 2
    assert inter.clean_n == 29
    with pytest.raises(ValueError):
        queues.compare(frame.iloc[1:])


def test_independent_comparisons():
    labels = {k: i for i, k in enumerate(run_combinations.SETUPS)}
    table = combinations.compare(sample(labels, range(31, 61)))
    primary = table.query("metric == 'all_person_time_s'")
    assert len(primary) == 18
    assert (primary.adjusted_low == primary["mean"]).all()
