"""Verification of S2 (conditional priority), of the initial delay and of the passenger load."""

from __future__ import annotations

import csv
import dataclasses
import math
from pathlib import Path

import pytest

from src.model.config import ScenarioConfig, load_network_config
from src.model.distributions import Uniform
from src.simulation.outputs import BUS_TRIPS_FILE, POLICY_LOG_FILE
from src.simulation.run import run_once
from src.simulation.sumo_command import TRIPINFO_FILE
from tests.integration.sumo_outputs import trips_xml


def _run(scenario: ScenarioConfig, out_root: Path, policy: str = "fixed") -> Path:
    return run_once(
        policy_name=policy,
        demand="normal",
        seed=1,
        network=load_network_config("toy", scenario.networks_dir),
        scenario=scenario,
        out_root=out_root,
    )


def _with(scenario: ScenarioConfig, **conditions: object) -> ScenarioConfig:
    return dataclasses.replace(
        scenario, conditional=dataclasses.replace(scenario.conditional, **conditions)
    )


def _with_initial_delay(scenario: ScenarioConfig, delay: Uniform | None) -> ScenarioConfig:
    level = dataclasses.replace(scenario.demand["normal"], initial_delay_s=delay)
    return dataclasses.replace(scenario, demand={"normal": level})


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _activations(run_dir: Path) -> list[dict[str, str]]:
    return [r for r in _csv(run_dir / POLICY_LOG_FILE) if r["event"] in ("granted", "clipped")]


def test_conditional_with_infinite_delay_threshold_equals_fixed(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    never = _with(scenario, delay_threshold_s=math.inf)
    fixed = _run(never, tmp_path / "fixed", "fixed")
    conditional = _run(never, tmp_path / "conditional", "conditional")
    assert trips_xml(conditional / TRIPINFO_FILE) == trips_xml(fixed / TRIPINFO_FILE)
    assert _activations(conditional) == []


def test_conditional_serves_only_late_buses_and_fewer_than_bus_priority(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    threshold_s = 0.0  # permissive: any late bus at an uncongested light
    permissive = _with(scenario, delay_threshold_s=threshold_s, use_queue=False, competition="off")
    permissive = _with_initial_delay(permissive, None)
    s1 = _activations(_run(permissive, tmp_path / "s1", "bus_priority"))
    s2 = _activations(_run(permissive, tmp_path / "s2", "conditional"))
    assert s2, "S2 never activated: the toy may be too uncongested for this check"
    assert len(s2) < len(s1)
    assert all(float(row["schedule_delay_s"]) > threshold_s for row in s2)


def test_conditional_without_conditions_equals_bus_priority(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    open_to_all = _with(scenario, use_delay=False, use_queue=False, competition="first_come")
    s1 = _run(open_to_all, tmp_path / "s1", "bus_priority")
    s2 = _run(open_to_all, tmp_path / "s2", "conditional")
    assert _activations(s1)
    assert trips_xml(s2 / TRIPINFO_FILE) == trips_xml(s1 / TRIPINFO_FILE)


def test_initial_delay_does_not_change_the_traffic_under_fixed_lights(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    without = _run(_with_initial_delay(scenario, None), tmp_path / "without")
    delayed = _run(_with_initial_delay(scenario, Uniform(0.0, 300.0)), tmp_path / "delayed")
    assert trips_xml(delayed / TRIPINFO_FILE) == trips_xml(without / TRIPINFO_FILE)
    pairs = list(zip(_csv(delayed / BUS_TRIPS_FILE), _csv(without / BUS_TRIPS_FILE), strict=True))
    assert pairs
    for late, normal in pairs:
        initial_s = float(late["initial_delay_s"])
        assert float(late["total_delay_s"]) == pytest.approx(
            float(normal["total_delay_s"]) + initial_s, abs=0.01
        )
        assert late["load_pax"] == normal["load_pax"]


def test_s2_acts_on_the_real_network_and_buses_are_the_same_as_under_s0(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    network = load_network_config("boavista", scenario.networks_dir)
    trips, buses = {}, {}
    for policy in ("fixed", "conditional"):
        run_dir = run_once(
            policy_name=policy,
            demand="peak",
            seed=1,
            network=network,
            scenario=scenario,
            out_root=tmp_path,
            end_s=1200.0,
        )
        trips[policy] = trips_xml(run_dir / TRIPINFO_FILE)
        buses[policy] = {
            row["bus_id"]: (row["initial_delay_s"], row["load_pax"])
            for row in _csv(run_dir / BUS_TRIPS_FILE)
        }
    served = _activations(run_dir)
    assert served
    assert all(float(row["schedule_delay_s"]) > 30.0 for row in served)
    assert trips["conditional"] != trips["fixed"]
    both = buses["fixed"].keys() & buses["conditional"].keys()
    assert len(both) > 10
    assert all(buses["fixed"][bus] == buses["conditional"][bus] for bus in both)


def test_s2_on_the_real_network_reports_its_limits(
    scenario: ScenarioConfig, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    run_once(
        policy_name="conditional",
        demand="normal",
        seed=1,
        network=load_network_config("boavista", scenario.networks_dir),
        scenario=scenario,
        out_root=tmp_path,
        end_s=5.0,
    )
    assert "G10_main_2 (7), G17_main_2 (5), G21_main_1 (5), G21_side_1 (7)" in caplog.text
    assert "not monitored" not in caplog.text
