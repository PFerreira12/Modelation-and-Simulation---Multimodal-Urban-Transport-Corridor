import pandas as pd
import pytest

from analysis.warmup import OUTCOMES, diagnostics, outcomes, profile, savings


def test_reject_incomplete_steps(tmp_path):
    path = tmp_path / "summary.xml"
    path.write_text('<summary><step time="0" running="1" halting="0" meanSpeed="8"/></summary>')
    with pytest.raises(ValueError, match="Incomplete"):
        profile(path)


def test_reference_is_paired_by_seed():
    blocks = pd.DataFrame([
        dict(start_s=start, seed=seed, demand="low", scenario="S0", running=seed * 10,
             meanSpeed=5, halting=92 if start == 900 else 100)
        for seed in range(1, 11) for start in [900, 2700, 3150, 3600, 4050]
    ])
    row = diagnostics(blocks.sample(frac=1, random_state=2)).iloc[0]
    assert row.halting_pct == -8
    assert row.running_half95_pct == 0
    assert row.within_10pct and not row.within_5pct


def test_departure_cutoff_inclusive(tmp_path):
    (tmp_path / "bus_trips.csv").write_text("bus_id,load_pax\nb,3\n")
    (tmp_path / "tripinfo.xml").write_text(
        '<trips><tripinfo id="b" vType="bus" depart="2250" duration="100" timeLoss="5"/>'
        '<tripinfo vType="car" depart="900" duration="70" timeLoss="6"/>'
        '<tripinfo vType="car" depart="2250" duration="20" timeLoss="2"/></trips>'
    )
    windows = outcomes(tmp_path)
    assert list(windows.car_trips) == [2, 1, 1, 1]
    assert list(windows.car_loss_s) == [4, 2, 2, 2]
    assert windows.iloc[-1].person_time_s == pytest.approx((300 + 20 * 1.56) / 4.56)


def test_direct_s1_s2_comparison():
    table = pd.DataFrame([
        dict(demand="normal", start_s=900, seed=seed, scenario=scenario,
             **dict.fromkeys(OUTCOMES, seed + value))
        for seed in range(1, 11)
        for scenario, value in [("S0", 8), ("S1", 1), ("S2", 4), ("S2_off", 5)]
    ])
    direct = savings(table).query("baseline == 'S2'").iloc[0]
    assert direct.person_time_s == 3 and direct.person_time_s_half95 == 0
    with pytest.raises(ValueError):
        savings(table.iloc[1:])
