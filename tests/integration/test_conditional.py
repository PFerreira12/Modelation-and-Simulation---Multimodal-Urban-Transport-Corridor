"""Verification of S2 (conditional priority) on the toy corridor."""

from __future__ import annotations

import csv
import dataclasses
import math
from pathlib import Path

import pytest

from src.model.config import ScenarioConfig, load_network_config
from src.simulation.outputs import POLICY_LOG_FILE
from src.simulation.run import run_once
from src.simulation.sumo_command import TRIPINFO_FILE
from tests.integration.sumo_outputs import trips_xml


def _run(scenario: ScenarioConfig, out_root: Path, policy: str) -> Path:
    return run_once(
        policy_name=policy,
        demand="normal",
        seed=1,
        network=load_network_config("toy", scenario.networks_dir),
        scenario=scenario,
        out_root=out_root,
    )


def _with_conditions(scenario: ScenarioConfig, delay_s: float, queue_veh: float) -> ScenarioConfig:
    conditions = dataclasses.replace(
        scenario.conditional, delay_threshold_s=delay_s, queue_threshold_veh=queue_veh
    )
    return dataclasses.replace(scenario, conditional=conditions)


def _activations(run_dir: Path) -> list[dict[str, str]]:
    with (run_dir / POLICY_LOG_FILE).open(encoding="utf-8", newline="") as handle:
        return [row for row in csv.DictReader(handle) if row["event"] in ("granted", "clipped")]


def test_conditional_with_infinite_delay_threshold_equals_fixed(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    never = _with_conditions(scenario, delay_s=math.inf, queue_veh=10)
    fixed = _run(never, tmp_path / "fixed", "fixed")
    conditional = _run(never, tmp_path / "conditional", "conditional")
    assert trips_xml(conditional / TRIPINFO_FILE) == trips_xml(fixed / TRIPINFO_FILE)
    assert _activations(conditional) == []


def test_conditional_serves_only_late_buses_and_fewer_than_bus_priority(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    threshold_s = 0.0  # permissive: any late bus at an uncongested light
    permissive = _with_conditions(scenario, delay_s=threshold_s, queue_veh=1000)
    s1 = _activations(_run(permissive, tmp_path / "s1", "bus_priority"))
    s2 = _activations(_run(permissive, tmp_path / "s2", "conditional"))
    assert s2, "S2 never activated: the toy may be too uncongested for this check"
    assert len(s2) < len(s1)
    assert all(float(row["schedule_delay_s"]) > threshold_s for row in s2)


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
