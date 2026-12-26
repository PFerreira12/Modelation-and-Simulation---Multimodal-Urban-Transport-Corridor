"""Tests for the run entry point that do not need SUMO (input checks happen before it starts)."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from src.model.config import load_network_config, load_scenario_config
from src.simulation.run import main, run_once


@pytest.mark.parametrize(
    "demand, error, message",
    [
        ("extreme", ValueError, "Unknown demand 'extreme'"),
        ("low", FileNotFoundError, "toy_low.rou.xml"),  # declared, but the toy has no such file
    ],
)
def test_demand_without_routes_is_rejected_before_sumo_starts(
    tmp_path: Path, demand: str, error: type[Exception], message: str
) -> None:
    scenario = load_scenario_config()
    network = load_network_config("toy", scenario.networks_dir)
    with pytest.raises(error, match=message):
        run_once(
            policy_name="fixed",
            demand=demand,
            seed=1,
            network=network,
            scenario=scenario,
            out_root=tmp_path,
        )
    assert not any(tmp_path.iterdir())  # nothing was written


def test_unknown_competition_rule_is_rejected_before_sumo_starts(tmp_path: Path) -> None:
    scenario = load_scenario_config()
    typo = dataclasses.replace(scenario.conditional, competition="delay_x_laod")
    with pytest.raises(ValueError, match="delay_x_laod.*delay_x_load"):
        run_once(
            policy_name="conditional",
            demand="normal",
            seed=1,
            network=load_network_config("toy", scenario.networks_dir),
            scenario=dataclasses.replace(scenario, conditional=typo),
            out_root=tmp_path,
        )
    assert not any(tmp_path.iterdir())


def test_cli_rejects_an_unknown_policy() -> None:
    with pytest.raises(SystemExit):
        main(["--policy", "magic", "--demand", "normal", "--seed", "1"])
