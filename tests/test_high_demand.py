from pathlib import Path

import pandas as pd
import pytest

from analysis.high_demand import METRICS, compare, queue_metrics, summarize_delta
from experiments.run_high_demand import SCALES, high_demand_command, plan
from experiments.run_volume import plan as volume_plan


def test_reuse_only_identical_runs():
    new = set(plan())
    all_jobs = set(plan(include_reused=True))
    assert len(new) == 300 and len(all_jobs) == 360
    assert all_jobs - set(volume_plan()) == new
    assert set(SCALES.values()) == {.425, .45, .475, .50}
    for job in new:
        args = high_demand_command(Path("out"), *job)
        assert args.count("--set") == 2
        assert args[-1] == f"demand.peak.car_scale={SCALES[job[0]]}"


def test_worst_lane_per_approach_minute(tmp_path):
    sensors = {"G17_side_1_lane1": 1, "G17_side_1_lane2": 3,
               "G17_side_2_lane1": 1, "G10_main_1_lane1": 2}
    (tmp_path / "detectors.add.xml").write_text(
        "<additional>" + "".join(f'<laneAreaDetector id="{k}"/>' for k in sensors) + "</additional>"
    )
    items = [f'<interval begin="{s}" end="{s+60}" id="{k}" jamLengthInVehiclesSum="{v*120}"/>'
             for s in range(900, 4500, 60) for k, v in sensors.items()]
    path = tmp_path / "detectors.xml"
    path.write_text("<root>" + "".join(items) + "</root>")
    assert queue_metrics(tmp_path) == dict(main_queue=2, side_queue=2, g17_side_queue=2)
    path.write_text("<root>" + "".join(items[:-1]) + "</root>")
    with pytest.raises(ValueError, match="Incomplete"):
        queue_metrics(tmp_path)


def test_t_interval_uses_29_degrees_of_freedom():
    delta = pd.Series(range(1, 31))
    stats = summarize_delta(delta, delta > 1)
    assert stats["n"] == 30
    assert stats["upper"] == pytest.approx(15.5 + 2.045229642 * delta.sem())
    assert stats["clean_n"] == 29 and stats["clean_mean"] == 16


def test_paired_savings_and_efficiency():
    rows = []
    for seed in range(1, 31):
        for policy, value, count in [("fixed", 120, 0), ("bus_priority", 110, 10),
                                     ("conditional", 112, 5)]:
            row = dict.fromkeys(METRICS, value + seed)
            row.update(policy=policy, seed=seed, car_scale=.5, hour_priorities=count,
                       car_people=40, bus_people=20, teleports=int(seed == 5 and policy == "fixed"))
            rows.append(row)
    data = pd.DataFrame(rows).drop(columns="efficiency").sample(frac=1, random_state=5)
    result, efficiency = compare(data)
    direct = result.query("reference == 'conditional'").set_index("metric")
    assert direct.loc["all_person_time_s", "mean"] == 2
    assert direct.loc["all_person_time_s", "fresh_n"] == 20
    assert direct.loc["efficiency", "clean_n"] == 29
    assert direct.loc["efficiency", "mean"] == pytest.approx(-.6)
    assert len(efficiency) == 60
    with pytest.raises(ValueError, match="Expected seeds"):
        compare(data.iloc[1:])
