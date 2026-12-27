from pathlib import Path

import pandas as pd
import pytest

from analysis.equity import changes, matched
from analysis.robustness import weighted, paired
from experiments import run_drain, run_baseline


def test_common_journeys_require_the_same_scheduled_departure_and_load():
    a = pd.DataFrame(dict(scheduled=[901, 902], mode=["bus", "car"], group=["x", "y"],
                          weight=[15., 1.56], duration=[45, 50]))
    b = a.iloc[:1].copy()
    b.duration += 5
    assert len(matched(dict(S0=a, S1=b))["S0"]) == 1
    for field in ("scheduled", "weight"):
        bad = b.copy()
        bad[field] += 1
        with pytest.raises(ValueError):
            matched(dict(S0=a, S1=bad))


def test_changes_use_people_and_keep_ties():
    assert changes(pd.Series([5, -2, 0]), pd.Series([2, 1, 1])) == dict(
        seconds=2, faster=50, slower=25, tied=25)


def test_capacity_and_car_reweighting():
    frame = pd.DataFrame(dict(mode=["bus", "car"], duration=[20, 10], weight=[80, 1.56]))
    assert weighted(frame, 2, 1.5) == pytest.approx((85*20 + 20) / 87)


def test_horizon_override_only_for_drainage():
    jobs = list(run_drain.plan())
    assert len(set(jobs)) == len(jobs) == 60
    assert run_drain.drain_command(Path("out"), *jobs[0])[-2:] == ["--end", "7200"]
    row = dict(zip(["label", "policy", "demand", "seed"], jobs[0]), network="boavista",
               end_s=7200, signals_safe=True, bus_trips=1, car_trips=1)
    with pytest.raises(ValueError):
        run_baseline.validate([row], {jobs[0]})
    run_baseline.validate([row], {jobs[0]}, end_s=run_drain.END_S)


def test_robustness_checks_pairing():
    data = pd.DataFrame([dict(seed=s, setup=k, seconds=s+i, scale=.5, window="drain")
                         for s in [1, 2] for i, k in enumerate(["S0", "S1", "S2"])])
    rows = list(paired(data, ["scale", "window"], 2))
    assert rows[-1]["mean"] == 1
    with pytest.raises(ValueError):
        list(paired(data.iloc[1:], ["scale", "window"], 2))


def test_late_entries_are_separate_from_hour_cohort(tmp_path):
    from analysis.equity import trips

    (tmp_path / "bus_trips.csv").write_text("bus_id,line_id\n")
    (tmp_path / "tripinfo.xml").write_text(
        '<tripinfos><tripinfo id="A_to_B.1" depart="4500" departDelay="1" '
        'vType="car" duration="50" timeLoss="3"/></tripinfos>')
    assert trips(tmp_path).empty
    assert trips(tmp_path, include_late=True).scheduled.iloc[0] == 4499
