"""Tests for the run entry point that do not need SUMO (input checks happen before it starts)."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.model.config import load_network_config, load_scenario_config
from src.simulation.run import main, run_once


def test_undeclared_demand_level_is_rejected_before_sumo_starts(tmp_path: Path) -> None:
    scenario = load_scenario_config()
    network = load_network_config("toy", scenario.networks_dir)
    with pytest.raises(ValueError, match="Unknown demand 'low'"):
        run_once(
            policy_name="fixed",
            demand="low",
            seed=1,
            network=network,
            scenario=scenario,
            out_root=tmp_path,
        )
    assert not any(tmp_path.iterdir())  # nothing was written


def test_cli_rejects_an_unknown_policy() -> None:
    with pytest.raises(SystemExit):
        main(["--policy", "magic", "--demand", "normal", "--seed", "1"])
