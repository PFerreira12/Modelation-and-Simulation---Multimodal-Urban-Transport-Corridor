"""Tests of the generated demand, using Gabriel's real generator (no SUMO run needed)."""

from __future__ import annotations

import dataclasses
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from src.model.config import (
    DemandLevel,
    NetworkConfig,
    load_network_config,
    load_scenario_config,
)
from src.model.timetable import ReferenceTimetable
from src.simulation import build_demand

NETWORKS_DIR = load_scenario_config().networks_dir
SHIPPED_SCALE = 0.4  # car scale of gabriel_sumo_osm/boavista.rou.xml (REPORT.md, D-2)


@pytest.fixture(scope="module")
def network() -> NetworkConfig:
    return load_network_config("boavista", NETWORKS_DIR)


@pytest.fixture(scope="module")
def shipped(network: NetworkConfig) -> ET.ElementTree:
    keep_comments = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    return ET.parse(network.sumocfg.parent / "boavista.rou.xml", keep_comments)


def _built(network: NetworkConfig, folder: Path, monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    monkeypatch.setattr(build_demand, "DEMAND_DIR", folder)
    return build_demand.build(network, [SHIPPED_SCALE])


def test_generated_peak_is_the_shipped_demand_without_until(
    network: NetworkConfig,
    shipped: ET.ElementTree,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    routes, _ = _built(network, tmp_path, monkeypatch)
    text = routes.read_text(encoding="utf-8")
    assert "until" not in text
    for stop in shipped.getroot().iter("stop"):
        del stop.attrib["until"]
    without_comments = ET.tostring(ET.fromstring(ET.canonicalize(ET.tostring(shipped.getroot()))))
    assert ET.tostring(ET.fromstring(ET.canonicalize(text))) == without_comments


def test_timetable_gives_a_planned_arrival_for_every_stop_of_every_bus(
    network: NetworkConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, timetable_file = _built(network, tmp_path, monkeypatch)
    root = ET.parse(network.sumocfg.parent / "boavista.rou.xml").getroot()
    routes = {route.get("id"): list(route.iter("stop")) for route in root.iter("route")}
    timetable = ReferenceTimetable.from_csv(timetable_file)
    checked = 0
    for flow in root.iter("flow"):
        if flow.get("type") != "bus":
            continue
        for stop in routes[flow.get("route")]:
            planned_s = float(stop.get("until")) - float(stop.get("duration"))
            assert timetable.planned_offset_s(flow.get("line"), stop.get("busStop")) == planned_s
            checked += 1
    assert checked == len(timetable.offsets_s) > 0


def test_missing_generated_file_names_the_command_that_builds_it(
    network: NetworkConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(build_demand, "DEMAND_DIR", tmp_path)
    level = DemandLevel("peak", car_scale=0.45, route_file=None)  # not a scale of the YAML
    with pytest.raises(FileNotFoundError) as error:
        build_demand.route_file(network, level, seed=1)
    command = next(line for line in str(error.value).splitlines() if "python -m" in line)
    arguments = command.partition("src.simulation.build_demand ")[2].split()
    assert build_demand.main(arguments) == 0
    assert build_demand.route_file(network, level, seed=1).is_file()
    assert build_demand.main(["--set", "demand.peak.car_scale=40"]) == 1  # out of range


def test_changing_the_scale_or_the_network_changes_the_file_name(
    network: NetworkConfig, tmp_path: Path
) -> None:
    inputs = (build_demand.GENERATOR, *build_demand.GENERATOR_INPUTS)
    for name in inputs:
        (tmp_path / name).parent.mkdir(exist_ok=True)
        shutil.copy2(network.sumocfg.parent / name, tmp_path / name)
    copy = dataclasses.replace(network, sumocfg=tmp_path / network.sumocfg.name)
    path = build_demand.generated_route_file(network, 0.4)
    assert build_demand.generated_route_file(copy, 0.4) == path  # same content, same file
    assert build_demand.generated_route_file(copy, 0.5) != path
    for name in inputs:
        with (tmp_path / name).open("a", encoding="utf-8") as handle:
            handle.write(" ")
        changed = build_demand.generated_route_file(copy, 0.4)
        assert changed != path, name
        path = changed


def test_a_level_can_use_its_own_route_file_per_seed(
    network: NetworkConfig, tmp_path: Path
) -> None:
    level = DemandLevel("peak", car_scale=None, route_file=str(tmp_path / "mine_{seed}.rou.xml"))
    (tmp_path / "mine_7.rou.xml").write_text("<routes/>", encoding="utf-8")
    assert build_demand.route_file(network, level, seed=7) == tmp_path / "mine_7.rou.xml"
    with pytest.raises(FileNotFoundError, match="mine_8.rou.xml"):
        build_demand.route_file(network, level, seed=8)


def test_route_files_of_the_network_come_before_the_demand_levels() -> None:
    toy = load_network_config("toy", NETWORKS_DIR)
    level = DemandLevel("peak", car_scale=0.4, route_file=None)
    assert build_demand.route_file(toy, level, seed=1).name == "toy_peak.rou.xml"
