from pathlib import Path

import pandas as pd
import pytest

from analysis.competition import comparisons, contested
from analysis.competition_replay import winner
from analysis.paired import TIMES
from experiments.run_competition import RULES, competition_command, plan
from src.model.config import load_scenario_config
from src.model.types import PriorityRequest, RivalComparison


def test_peak_competition_plan():
    jobs = list(plan())
    assert len(set(jobs)) == len(jobs) == 30
    assert set(RULES) == {"delay_x_load", "first_come", "off"}
    for rule in RULES:
        args = competition_command(Path("out"), rule, "conditional", "peak", 1)
        assert args.count("--set") == 2
        assert load_scenario_config(overrides=[args[-1]]).conditional.competition == rule
        for seed in range(1, 11):
            assert (rule, "conditional", "peak", seed) in jobs


def test_lost_request_is_only_logged():
    rival = RivalComparison(rival_id="b", score=1, rival_score=2, won=False)
    assert winner(PriorityRequest("X", "a", 0, 5, 7, rival=rival)) is None
    assert winner(PriorityRequest("X", "a", 0, 5, 7)) == "a"


def test_contested_grants_only(tmp_path):
    (tmp_path / "policy_log.csv").write_text(
        "event,rival_id\ngranted,b\ndenied,c\nclipped,\nended,\n"
    )
    assert contested(tmp_path, "delay_only", 2)["priorities_with_rival"] == 1
    assert contested(tmp_path, "off", 2)["priorities_with_rival"] is None


def test_competition_pairing():
    rows = []
    for seed in range(1, 11):
        for i, rule in enumerate(["fixed", "bus_priority", "delay_only", *RULES]):
            rows.append(dict(seed=seed, policy=rule if i < 2 else "conditional",
                             competition=rule, priorities=1, teleports=0, priorities_with_rival=0,
                             **dict.fromkeys(TIMES, seed + i)))
    runs = pd.DataFrame(rows).sample(frac=1, random_state=5)
    result = comparisons(runs)
    assert len(result) == 12
    row = result.query("rule == 'delay_x_load' and reference == 'delay_only'").iloc[0]
    assert row.lower_all_person_time_s == row.upper_all_person_time_s == -1
    with pytest.raises(ValueError):
        comparisons(runs.iloc[1:])
