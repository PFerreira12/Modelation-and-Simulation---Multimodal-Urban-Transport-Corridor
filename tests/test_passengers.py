"""Small hand-calculated journeys for the person-weighted baseline."""

import pytest

from analysis.passengers import measure


@pytest.fixture
def trips(tmp_path):
    (tmp_path / "config_resolved.yaml").write_text(
        "network: {warm_up_s: 900, bus_vtypes: {bus: bus}}"
    )
    (tmp_path / "bus_trips.csv").write_text(
        "bus_id,entry_time_s,load_pax,travel_time_s\n"
        "early,899,25,1000\nb1,900,2,100\nb2,901,4,40\nb3,902,0,500\n"
    )
    (tmp_path / "tripinfo.xml").write_text(
        '<tripinfos><tripinfo id="early" depart="899" vType="bus"/>'
        '<tripinfo id="b1" depart="900" vType="bus"/>'
        '<tripinfo id="b2" depart="901" vType="bus"/>'
        '<tripinfo id="b3" depart="902" vType="bus"/>'
        '<tripinfo depart="899" vType="car" duration="900"/>'
        '<tripinfo depart="900" vType="car" duration="30"/>'
        '<tripinfo depart="920" vType="car" duration="20"/></tripinfos>'
    )
    return tmp_path


def test_person_weighting_and_warmup(trips):
    stats = measure(trips, 2)
    assert stats["bus_trips"] == 3
    assert stats["car_trips"] == 2
    assert stats["bus_person_time_s"] == 60
    assert stats["car_person_time_s"] == 25
    assert stats["all_person_time_s"] == (360 + 100) / 10
    assert measure(trips, 1.56)["all_person_time_s"] == pytest.approx((360 + 78) / 9.12)


@pytest.mark.parametrize("occupancy", [0.9, float("nan"), float("inf")])
def test_bad_car_occupancy(trips, occupancy):
    with pytest.raises(ValueError):
        measure(trips, occupancy)


@pytest.mark.parametrize("change", ["b2,901,,40", "b2,901,-1,40", "other,901,4,40"])
def test_missing_or_inconsistent_bus_data(trips, change):
    path = trips / "bus_trips.csv"
    path.write_text(path.read_text().replace("b2,901,4,40", change))
    with pytest.raises(ValueError):
        measure(trips, 1.56)
