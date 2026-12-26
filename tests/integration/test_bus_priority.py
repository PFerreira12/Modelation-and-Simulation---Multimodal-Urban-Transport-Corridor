"""Verification of S1 (bus priority) and of the signal actuation path on the toy corridor."""

from __future__ import annotations

import csv
import dataclasses
from pathlib import Path

import pytest

from src.integration.traci_adapter import TraciAdapter
from src.model.config import ScenarioConfig, load_network_config
from src.model.types import SignalCommand
from src.simulation.build_demand import route_file
from src.simulation.outputs import BUS_TRIPS_FILE, POLICY_LOG_FILE
from src.simulation.run import run_once
from src.simulation.signal_audit import SIGNAL_RECORD_FILE, read_signal_record
from src.simulation.sumo_command import TRIPINFO_FILE, build_sumo_command
from tests.integration.sumo_outputs import trips_xml as _trips

# Toy program (toy.net.xml): 90 s cycle; the main green (link 3) runs from 0 to 42 s.
CYCLE_S = 90.0
MAIN_GREEN_END_S = 42.0
MAIN_LINK = 3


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
        route_file=route_file(network, scenario.demand["normal"], 1),
        seed=1,
        out_dir=tmp_path,
        sumo_binary=scenario.sumo_binary,
        end_s=200.0,
    )
    with TraciAdapter(command, bus_vtypes=("bus",), observed_tls=("J1",)) as adapter:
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

    def mean_shift_s(run_dir: Path) -> float:
        """Mean distance between the real end of each main green and the original schedule."""
        shifts = []
        for changes in read_signal_record(run_dir / SIGNAL_RECORD_FILE).values():
            for time_s, state in changes:
                if state[MAIN_LINK] == "y":
                    late_s = (time_s - MAIN_GREEN_END_S) % CYCLE_S
                    shifts.append(min(late_s, CYCLE_S - late_s))
        return sum(shifts) / len(shifts)

    assert mean_shift_s(recovered) < mean_shift_s(drifting) / 2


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
