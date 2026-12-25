"""Tests for loading and validating the YAML configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.model.config import REPO_ROOT, ConfigError, load_network_config, load_scenario_config
from src.model.types import ApproachRole, LineType

BUSES = """
buses:
  vtypes: {bus: bus}
  load_pax: {bus: null}
"""


def _network_file(
    tmp_path: Path, *, buses: str = BUSES, route_file: str = "r.xml", step: str = "1"
) -> None:
    (tmp_path / "net.sumocfg").write_text("<configuration/>", encoding="utf-8")
    (tmp_path / "net.yaml").write_text(
        f"name: net\n"
        f"sumocfg: {tmp_path / 'net.sumocfg'}\n"
        f"route_file: {route_file}\n"
        f"step_length_s: {step}\n"
        f"end_s: 60\n"
        f"{buses}",
        encoding="utf-8",
    )


def test_repository_scenario_config_loads() -> None:
    scenario = load_scenario_config()
    assert scenario.demand_levels == ("normal", "peak")
    assert scenario.networks_dir == REPO_ROOT / "config" / "networks"


def test_toy_network_config_loads_and_resolves_route_files() -> None:
    scenario = load_scenario_config()
    network = load_network_config("toy", scenario.networks_dir)
    assert network.step_length_s == 0.5
    assert network.sumocfg.is_file()
    for level in scenario.demand_levels:
        assert network.route_file(level, seed=1).is_file()


def test_toy_bus_settings_map_vtypes_to_line_types() -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    assert network.buses.vtypes == {"bus": LineType.BUS, "metrobus": LineType.METROBUS}
    assert network.buses.timetable("peak").planned_offset_s("L1", "END") is not None


def test_route_file_pattern_accepts_demand_and_seed(tmp_path: Path) -> None:
    _network_file(tmp_path, route_file="demand/{demand}_{seed}.rou.xml")
    network = load_network_config("net", tmp_path)
    assert network.route_file("peak", 7) == REPO_ROOT / "demand" / "peak_7.rou.xml"


@pytest.mark.parametrize("bad_value", ["0", "-0.5", "fast", "true"])
def test_non_positive_or_non_numeric_step_length_is_rejected(
    tmp_path: Path, bad_value: str
) -> None:
    _network_file(tmp_path, step=bad_value)
    with pytest.raises(ConfigError, match="step_length_s"):
        load_network_config("net", tmp_path)


def test_missing_key_is_reported_with_its_name(tmp_path: Path) -> None:
    (tmp_path / "incomplete.yaml").write_text("name: incomplete\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="sumocfg"):
        load_network_config("incomplete", tmp_path)


def test_missing_network_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_network_config("does_not_exist", tmp_path)


def test_bus_settings_without_timetable_give_an_empty_timetable(tmp_path: Path) -> None:
    _network_file(tmp_path)
    network = load_network_config("net", tmp_path)
    assert network.buses.timetable_pattern is None
    assert network.buses.load_pax == {LineType.BUS: None}
    assert network.buses.timetable("normal").planned_offset_s("L1", "END") is None


@pytest.mark.parametrize(
    "buses, message",
    [
        ("buses:\n  vtypes: {bus: tram}\n  load_pax: {bus: 1}\n", "unknown line type"),
        ("buses:\n  vtypes: {bus: bus}\n  load_pax: {bus: -3}\n", "load_pax.bus"),
        ("buses:\n  vtypes: {mb: metrobus}\n  load_pax: {bus: 1}\n", "no entry for"),
        ("buses:\n  load_pax: {bus: 1}\n", "vtypes"),
    ],
)
def test_invalid_bus_settings_are_rejected(tmp_path: Path, buses: str, message: str) -> None:
    _network_file(tmp_path, buses=buses)
    with pytest.raises(ConfigError, match=message):
        load_network_config("net", tmp_path)


def test_timetable_pattern_loads_one_file_per_demand_level(tmp_path: Path) -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    normal = network.buses.timetable("normal").planned_offset_s("L1", "END")
    peak = network.buses.timetable("peak").planned_offset_s("L1", "END")
    assert normal is not None and peak is not None and normal != peak


def test_missing_timetable_for_a_demand_level_is_reported(tmp_path: Path) -> None:
    _network_file(tmp_path, buses=BUSES + "  timetable: missing_{demand}.csv\n")
    network = load_network_config("net", tmp_path)
    with pytest.raises(FileNotFoundError, match="missing_peak.csv"):
        network.buses.timetable("peak")


def test_toy_approaches_load_with_default_detector_length() -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    assert len(network.approaches) == 12
    cross = [a for a in network.approaches if a.role is ApproachRole.CROSS]
    assert len(cross) == 6 and all(len(a.lanes) == 1 for a in cross)
    assert {a.detector_length_m for a in network.approaches} == {80.0}
    assert network.approaches[0].detector_ids() == ("e2_W_J1_0", "e2_W_J1_1")


def test_duplicate_approach_lanes_are_rejected(tmp_path: Path) -> None:
    approaches = (
        "detector_length_m: 50\n"
        "approaches:\n"
        "  - {id: A, tls: J1, role: main, lanes: [x_0]}\n"
        "  - {id: B, tls: J1, role: cross, lanes: [x_0]}\n"
    )
    _network_file(tmp_path, buses=BUSES + approaches)
    with pytest.raises(ConfigError, match="unique"):
        load_network_config("net", tmp_path)


def test_unknown_approach_role_is_rejected(tmp_path: Path) -> None:
    approaches = (
        "detector_length_m: 50\napproaches:\n  - {id: A, tls: J1, role: side, lanes: [x]}\n"
    )
    _network_file(tmp_path, buses=BUSES + approaches)
    with pytest.raises(ConfigError, match="role"):
        load_network_config("net", tmp_path)
