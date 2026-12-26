"""Tests for building the SUMO command line."""

from __future__ import annotations

from pathlib import Path

from src.model.config import load_network_config, load_scenario_config
from src.simulation.sumo_command import build_sumo_command


def _option(command: list[str], name: str) -> str:
    return command[command.index(name) + 1]


def test_command_sets_seed_step_horizon_demand_and_redirects_all_outputs(tmp_path: Path) -> None:
    scenario = load_scenario_config()
    network = load_network_config("toy", scenario.networks_dir)
    command = build_sumo_command(
        network,
        route_file=tmp_path / "my.rou.xml",
        seed=3,
        out_dir=tmp_path,
        sumo_binary="sumo",
        end_s=120.0,
    )
    assert command[0] == "sumo"
    assert _option(command, "--seed") == "3"
    assert _option(command, "--step-length") == "0.5"
    assert _option(command, "--end") == "120.0"
    assert _option(command, "--route-files").endswith("my.rou.xml")
    for output in ("--tripinfo-output", "--summary-output", "--statistic-output"):
        assert Path(_option(command, output)).parent == tmp_path.resolve()
