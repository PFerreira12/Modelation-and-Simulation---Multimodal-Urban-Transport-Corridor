"""Verification of the Mesa-TraCI bridge.

With the Fixed policy the Mesa layer must not change anything: every trip must be identical to
a native SUMO run of the same command. The native run does not even load the generated queue
detectors, so the test also shows that measuring does not disturb the traffic. If these tests
fail, the bridge is wrong.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from src.model.config import (
    REPO_ROOT,
    BusSettings,
    NetworkConfig,
    ScenarioConfig,
    load_network_config,
)
from src.model.types import LineType
from src.simulation.run import run_once
from src.simulation.sumo_command import TRIPINFO_FILE, build_sumo_command
from tests.integration.sumo_outputs import trips_xml as _trips

GABRIEL_SUMO_DIR = REPO_ROOT / "gabriel_sumo_osm" / "sumo"


def _native_trips(
    network: NetworkConfig, scenario: ScenarioConfig, out_dir: Path, *, seed: int, end_s: float
) -> str:
    out_dir.mkdir(parents=True)
    command = build_sumo_command(
        network,
        demand="normal",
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


def test_fixed_policy_through_bridge_matches_native_sumo_on_gabriels_network(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    sumocfg = GABRIEL_SUMO_DIR / "boavista.sumocfg"
    routes = GABRIEL_SUMO_DIR / "boavista.rou.xml"
    if not (sumocfg.is_file() and routes.is_file()):
        pytest.skip("Gabriel's Boavista scenario is not in the repository.")
    # Interim check on the network as it is today; replaced by config/networks/boavista.yaml (M6).
    network = NetworkConfig(
        name="boavista_current",
        sumocfg=sumocfg,
        route_file_pattern=str(routes),
        step_length_s=0.5,
        end_s=900.0,  # includes a bus ending its last stop and leaving in one step (840.5 s)
        buses=BusSettings(
            vtypes={"bus": LineType.BUS}, load_pax={LineType.BUS: None}, timetable_pattern=None
        ),
    )
    native = _native_trips(network, scenario, tmp_path / "native", seed=42, end_s=network.end_s)
    bridge = _bridge_trips(network, scenario, tmp_path / "bridge", seed=42, end_s=network.end_s)
    assert bridge == native


def test_same_seed_gives_identical_trips_and_another_seed_does_not(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    network = load_network_config("toy", scenario.networks_dir)
    first = _bridge_trips(network, scenario, tmp_path / "a", seed=11, end_s=600.0)
    second = _bridge_trips(network, scenario, tmp_path / "b", seed=11, end_s=600.0)
    other_seed = _bridge_trips(network, scenario, tmp_path / "c", seed=12, end_s=600.0)
    assert first == second
    assert first != other_seed
