"""Shared fixtures for tests that run SUMO. They skip cleanly when SUMO is not available."""

from __future__ import annotations

import dataclasses
import shutil

import pytest

from src.model.config import ScenarioConfig, load_scenario_config


@pytest.fixture(scope="session")
def scenario() -> ScenarioConfig:
    """Repository scenario config, with the SUMO binary resolved on PATH (skip if missing)."""
    pytest.importorskip("traci", reason="TraCI is not installed.")
    binary = shutil.which("sumo")
    if binary is None:
        pytest.skip("'sumo' binary is not available on PATH.")
    return dataclasses.replace(load_scenario_config(), sumo_binary=binary)
