"""Verification of the Mesa-TraCI bridge.

With the Fixed policy the Mesa layer must not change anything: every trip must be identical to
a native SUMO run of the same command. The native run does not even load the generated queue
detectors, so the test also shows that measuring does not disturb the traffic. If these tests
fail, the bridge is wrong.
"""

from __future__ import annotations

import dataclasses
import subprocess
from pathlib import Path

import pytest

from src.model.config import (
    NetworkConfig,
    ScenarioConfig,
    load_network_config,
)
from src.simulation.build_demand import route_file
from src.simulation.outputs import POLICY_LOG_FILE
from src.simulation.run import run_once
from src.simulation.sumo_command import TRIPINFO_FILE, build_sumo_command
from tests.integration.sumo_outputs import trips_xml as _trips


# Long enough for buses to cross several signal groups and end trips at their last stop.
BOAVISTA_END_S = 900.0


def _native_trips(
    network: NetworkConfig, scenario: ScenarioConfig, out_dir: Path, *, seed: int, end_s: float
) -> str:
    out_dir.mkdir(parents=True)
    command = build_sumo_command(
        network,
        route_file=route_file(network, scenario.demand["normal"], seed),
        seed=seed,
        out_dir=out_dir,
        sumo_binary=scenario.sumo_binary,
        end_s=end_s,
    )
    subprocess.run(command, check=True, capture_output=True)
    return _trips(out_dir / TRIPINFO_FILE)


def _bridge_trips(
    network: NetworkConfig, scenario: ScenarioConfig, out_root: Path, *, seed: int, end_s: float
) -> str:
    run_dir = run_once(
        policy_name="fixed",
        demand="normal",
        seed=seed,
        network=network,
        scenario=scenario,
        out_root=out_root,
        end_s=end_s,
    )
    return _trips(run_dir / TRIPINFO_FILE)


def test_fixed_policy_through_bridge_matches_native_sumo_on_toy(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    network = load_network_config("toy", scenario.networks_dir)
    native = _native_trips(network, scenario, tmp_path / "native", seed=5, end_s=network.end_s)
    bridge = _bridge_trips(network, scenario, tmp_path / "bridge", seed=5, end_s=network.end_s)
    assert bridge == native


def test_fixed_policy_through_bridge_matches_native_sumo_on_boavista(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    network = load_network_config("boavista", scenario.networks_dir)
    native = _native_trips(network, scenario, tmp_path / "native", seed=42, end_s=BOAVISTA_END_S)
    bridge = _bridge_trips(network, scenario, tmp_path / "bridge", seed=42, end_s=BOAVISTA_END_S)
    assert bridge == native


@pytest.mark.parametrize("network_name, end_s", [("toy", 1800.0), ("boavista", BOAVISTA_END_S)])
def test_libsumo_and_traci_give_identical_runs(
    scenario: ScenarioConfig, tmp_path: Path, network_name: str, end_s: float
) -> None:
    pytest.importorskip("libsumo", reason="libsumo is optional and not installed.")
    network = load_network_config(network_name, scenario.networks_dir)
    outputs = {}
    for backend in ("traci", "libsumo"):
        run_dir = run_once(
            policy_name="bus_priority",
            demand="normal",
            seed=3,
            network=network,
            scenario=dataclasses.replace(scenario, backend=backend),
            out_root=tmp_path / backend,
            end_s=end_s,
        )
        log = (run_dir / POLICY_LOG_FILE).read_text(encoding="utf-8")
        assert "granted" in log  # the comparison must include signal commands
        outputs[backend] = (_trips(run_dir / TRIPINFO_FILE), log)
    assert outputs["libsumo"] == outputs["traci"]


def test_same_seed_gives_identical_trips_and_another_seed_does_not(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    network = load_network_config("toy", scenario.networks_dir)
    first = _bridge_trips(network, scenario, tmp_path / "a", seed=11, end_s=600.0)
    second = _bridge_trips(network, scenario, tmp_path / "b", seed=11, end_s=600.0)
    other_seed = _bridge_trips(network, scenario, tmp_path / "c", seed=12, end_s=600.0)
    assert first == second
    assert first != other_seed
