from pathlib import Path

import pandas as pd
import pytest

from analysis.delay import comparisons
from analysis.paired import TIMES
from experiments.run_delay import TRIALS, delay_command, plan


def test_delay_design():
    jobs = list(plan())
    assert len(set(jobs)) == len(jobs) == 80
    assert set(TRIALS.values()) == {(t, i) for t in (0, 15, 60, 120) for i in (False, True)}
    for job in jobs:
        label, policy, demand, seed = job
        assert (policy, demand) == ("conditional", "peak")
        assert 1 <= seed <= 10
        threshold, initial = TRIALS[label]
        args = delay_command(Path("out"), *job)
        assert f"conditional.delay_threshold_s={threshold}" in args
        assert args[args.index("--label") + 1] == label
        assert args.count("--set") == (2 if initial else 5)
        for level in ("low", "normal", "peak"):
            assert (f"demand.{level}.initial_delay_s=off" in args) == (not initial)


def test_paired_delay_comparisons():
    rows = []
    for seed in range(1, 11):
        for policy in ("fixed", "bus_priority", "conditional"):
            pairs = [*TRIALS.values(), (30, True), (30, False)] if policy == "conditional" else [(30, True)]
            for threshold, initial in pairs:
                value = seed + threshold + int(initial)
                rows.append(dict(seed=seed, policy=policy, threshold_s=threshold,
                                 initial_delay=initial, priorities=1,
                                 teleports=int(seed == 1 and threshold == 15),
                                 **dict.fromkeys(TIMES, value)))
    runs = pd.DataFrame(rows).sample(frac=1, random_state=1)
    result = comparisons(runs)
    assert len(result) == 37
    same = result.query("reference == 'S2_30' and threshold_s == 15")
    assert (same.lower_all_person_time_s == 15).all()
    assert (same.pairs_without_teleports == 9).all()
    direct = result.query("reference == 'S2_without_initial'")
    assert len(direct) == 5
    assert (direct.saved_all_person_time_s == -1).all()
    with pytest.raises(ValueError):
        comparisons(runs.iloc[1:])
