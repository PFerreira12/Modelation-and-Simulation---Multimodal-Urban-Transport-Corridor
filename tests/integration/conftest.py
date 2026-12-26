"""Shared fixtures for tests that run SUMO. They skip cleanly when SUMO is not available."""

from __future__ import annotations

import dataclasses
import shutil

import pytest

from src.model.config import ScenarioConfig, load_network_config, load_scenario_config
from src.simulation import build_demand


@pytest.fixture(scope="session")
def scenario() -> ScenarioConfig:
    """Repository scenario config, with the SUMO binary resolved on PATH (skip if missing)."""
    pytest.importorskip("traci", reason="TraCI is not installed.")
    binary = shutil.which("sumo")
    if binary is None:
        pytest.skip("'sumo' binary is not available on PATH.")
    scenario = dataclasses.replace(load_scenario_config(), sumo_binary=binary)
    _build_missing_demand(scenario)
    return scenario


def _build_missing_demand(scenario: ScenarioConfig) -> None:
    """Build the demand of the real network on a fresh clone or after a network change."""
    network = load_network_config("boavista", scenario.networks_dir)
    try:
        for level in scenario.demand.values():
            build_demand.route_file(network, level, seed=1)
    except FileNotFoundError:
        build_demand.main(["--network", "boavista"])
