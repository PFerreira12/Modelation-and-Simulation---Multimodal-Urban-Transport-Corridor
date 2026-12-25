"""Verification of S1 (bus priority) and of the signal actuation path on the toy corridor."""

from __future__ import annotations

import csv
import dataclasses
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from src.integration.traci_adapter import TraciAdapter
from src.model.config import ScenarioConfig, load_network_config
from src.model.types import SignalCommand
from src.simulation.outputs import BUS_TRIPS_FILE, POLICY_LOG_FILE, RUN_META_FILE
from src.simulation.run import run_once
from src.simulation.sumo_command import TRIPINFO_FILE, build_sumo_command
from tests.integration.sumo_outputs import trips_xml as _trips


def _run(scenario: ScenarioConfig, out_root: Path, policy: str, seed: int = 1) -> Path:
    network = load_network_config("toy", scenario.networks_dir)
    return run_once(
        policy_name=policy,
        demand="normal",
        seed=seed,
        network=network,
        scenario=scenario,
        out_root=out_root,
    )


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_phase_duration_command_moves_the_next_switch_by_exactly_the_change(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    network = load_network_config("toy", scenario.networks_dir)
    command = build_sumo_command(
        network,
        demand="normal",
        seed=1,
        out_dir=tmp_path,
        sumo_binary=scenario.sumo_binary,
        end_s=200.0,
    )
    with TraciAdapter(command, bus_vtypes=("bus",), controlled_tls=("J1",)) as adapter:
        adapter.advance(10.0)  # J1 is in its first green phase (42 s)
        (before,) = adapter.observe().signals
        adapter.apply([SignalCommand("J1", before.remaining_s + 7.0)])
        adapter.advance(10.5)
        (after,) = adapter.observe().signals
    assert after.phase_index == before.phase_index
    assert after.remaining_s == pytest.approx(before.remaining_s + 7.0 - 0.5)


def test_bus_priority_without_detection_horizon_equals_fixed(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    silent = dataclasses.replace(
        scenario, detection=dataclasses.replace(scenario.detection, detection_eta_s=0.0)
    )
    fixed = _run(silent, tmp_path / "fixed", "fixed")
    priority = _run(silent, tmp_path / "priority", "bus_priority")
    assert _trips(priority / TRIPINFO_FILE) == _trips(fixed / TRIPINFO_FILE)
    assert _csv(priority / POLICY_LOG_FILE) == []


def test_cycle_recovery_keeps_lights_on_schedule(scenario: ScenarioConfig, tmp_path: Path) -> None:
    without = dataclasses.replace(
        scenario, safety=dataclasses.replace(scenario.safety, cycle_recovery=False)
    )
    with_recovery = dataclasses.replace(
        scenario, safety=dataclasses.replace(scenario.safety, cycle_recovery=True)
    )
    drifting = _run(without, tmp_path / "off", "bus_priority")
    recovered = _run(with_recovery, tmp_path / "on", "bus_priority")

    def max_drift(run_dir: Path) -> float:
        meta = json.loads((run_dir / RUN_META_FILE).read_text(encoding="utf-8"))
        return max(abs(drift) for drift in meta["final_drift_s"].values())

    def main_street_time_loss(run_dir: Path) -> float:
        trips = ET.parse(run_dir / TRIPINFO_FILE).getroot().iter("tripinfo")
        losses = [float(t.get("timeLoss")) for t in trips if t.get("id").startswith("car_main")]
        return sum(losses) / len(losses)

    assert max_drift(recovered) <= scenario.safety.max_extension_s
    assert max_drift(drifting) > max_drift(recovered)
    assert main_street_time_loss(recovered) <= main_street_time_loss(drifting)


def test_bus_priority_lowers_bus_travel_time_within_the_safety_envelope(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    fixed = _run(scenario, tmp_path / "fixed", "fixed")
    priority = _run(scenario, tmp_path / "priority", "bus_priority")

    def mean_travel(run_dir: Path) -> float:
        trips = _csv(run_dir / BUS_TRIPS_FILE)
        return sum(float(t["travel_time_s"]) for t in trips) / len(trips)

    assert mean_travel(priority) < mean_travel(fixed)
    log = _csv(priority / POLICY_LOG_FILE)
    granted = [row for row in log if row["event"] in ("granted", "clipped")]
    assert granted
    safety = scenario.safety
    for row in granted:
        if row["request_kind"] == "extend_green":
            assert 0 < float(row["extension_s"]) <= safety.max_extension_s + 1e-9
        else:
            assert float(row["remaining_after_s"]) >= 0
            assert float(row["extension_s"]) < 0
