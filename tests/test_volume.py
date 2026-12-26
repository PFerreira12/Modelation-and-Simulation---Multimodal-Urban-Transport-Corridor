from pathlib import Path

import pandas as pd
import pytest

from analysis.paired import TIMES
from analysis.volume import comparisons, route_info, traffic
from experiments.run_volume import REFERENCE, SCALES, plan, volume_command
from src.model.config import load_scenario_config


def test_volume_plan_changes_only_car_scale():
    jobs = list(plan())
    assert len(set(jobs)) == len(jobs) == 210
    assert REFERENCE == 0.4
    assert set(SCALES.values()) == {.2, .24, .28, .32, .36, .45, .5}
    peak = load_scenario_config().demand["peak"]
    for label, scale in SCALES.items():
        for seed in range(1, 11):
            for policy in ("fixed", "bus_priority", "conditional"):
                assert (label, policy, "peak", seed) in jobs
        args = volume_command(Path("out"), label, "conditional", "peak", 1)
        assert args.count("--set") == 2
        trial = load_scenario_config(overrides=[args[-1]]).demand["peak"]
        assert trial.car_scale == scale
        assert trial.initial_delay_s == peak.initial_delay_s
        assert trial.load_pax == peak.load_pax


def test_volume_pairs_only_within_scale():
    rows = []
    for scale in [.2, .4]:
        for seed in range(1, 11):
            for policy, factor in [("fixed", 100), ("bus_priority", 70), ("conditional", 80)]:
                rows.append(dict(seed=seed, policy=policy, car_scale=scale,
                                 teleports=int(seed == 5 and policy == "conditional"),
                                 **dict.fromkeys(TIMES, seed + factor * scale)))
    frame = pd.DataFrame(rows).sample(frac=1, random_state=1)
    result = comparisons(frame)
    assert len(result) == 6
    direct = result.query("reference == 'conditional'")
    assert direct.pairs_without_teleports.tolist() == [9, 9]
    assert direct.lower_all_person_time_s.tolist() == [2, 4]
    with pytest.raises(ValueError):
        comparisons(frame.iloc[1:])


def test_route_info_excludes_ramp_and_detects_bus_changes(tmp_path):
    path = tmp_path / "flows.xml"
    source = ('<routes><route id="b" edges="a b"/>'
              '<flow type="bus" route="b" period="600"/>'
              '<flow type="car" begin="0" probability="0.05"/>'
              '<flow type="car" begin="900" probability="0.1"/></routes>')
    path.write_text(source)
    signature, count, rate = route_info(path)
    assert (count, rate) == (1, 360)
    path.write_text(source.replace("600", "900"))
    assert route_info(path)[0] != signature


def test_traffic_rejects_missing_steps(tmp_path):
    (tmp_path / "statistics.xml").write_text("<stats><vehicles/><safety/></stats>")
    (tmp_path / "summary.xml").write_text("<summary/>")
    with pytest.raises(ValueError, match="Incomplete"):
        traffic(tmp_path)
