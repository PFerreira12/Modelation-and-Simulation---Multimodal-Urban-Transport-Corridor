from pathlib import Path

import pandas as pd
import pytest

from analysis.lockout import TIMES, comparisons
from experiments.run_lockout import INTERVALS, POLICIES, lockout_command, plan


def test_peak_design():
    jobs = list(plan())
    assert len(set(jobs)) == len(jobs) == 60
    assert {job[2] for job in jobs} == {"peak"}
    assert set(INTERVALS.values()) == {0, 45, 180}
    for job in jobs:
        args = lockout_command(Path("out"), *job)
        assert args[-2:] == ["--set", f"safety.lockout_s={INTERVALS[job[0]]}"]
        assert args.count("--set") == 2


def test_compare_reference_and_pair_by_seed():
    rows = []
    for seed in range(1, 11):
        for policy in ("fixed", *POLICIES):
            for interval in ([90] if policy == "fixed" else [0, 45, 90, 180]):
                value = 2 * seed + interval + (policy == "conditional")
                rows.append(dict(seed=seed, policy=policy, lockout_s=interval,
                                 priorities=12, teleports=0, **dict.fromkeys(TIMES, value)))
    runs = pd.DataFrame(rows).sample(frac=1, random_state=1)
    result = comparisons(runs)
    assert len(result) == 22
    assert (result.query("reference_s == 45 and reference == policy").saved_all_person_time_s == 45).all()
    same = result.query("reference == policy and lockout_s == 45")
    assert len(same) == 2
    assert (same.lower_all_person_time_s == 45).all()
    direct = result.query("reference == 'conditional' and policy == 'bus_priority'")
    assert len(direct) == 4
    assert (direct.saved_all_person_time_s == 1).all()
    with pytest.raises(ValueError):
        comparisons(runs.iloc[1:])
