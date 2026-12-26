"""Tests of the saved settings and of the rule "one label, one setup" (no SUMO needed)."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pytest

from src.model.config import (
    ConfigError,
    NetworkConfig,
    load_network_config,
    load_scenario_config,
)
from src.simulation.run_folder import CONFIG_FILE, check_label, resolved_config, write_config

SCENARIO = load_scenario_config()


@pytest.fixture
def network() -> NetworkConfig:
    return load_network_config("toy", SCENARIO.networks_dir)


def _config(network: NetworkConfig, routes: Path, **changes: Any) -> dict[str, Any]:
    run = {"policy": "fixed", "demand": "peak", "seed": 1}
    run.update((key, changes.pop(key)) for key in list(changes) if key in run)
    sumo_version = changes.pop("sumo_version", "1.28.0")
    scenario = load_scenario_config(overrides=changes.pop("overrides", []))
    return resolved_config(
        scenario,
        dataclasses.replace(network, **changes),
        sumo_version=sumo_version,
        run=run,
        run_files=[routes],
    )


@pytest.fixture
def routes(tmp_path: Path) -> Path:
    path = tmp_path / "routes.xml"
    path.write_text("<routes/>", encoding="utf-8")
    return path


@pytest.fixture
def label_dir(network: NetworkConfig, routes: Path, tmp_path: Path) -> Path:
    """A label that holds one S0 run at peak with seed 1."""
    run_dir = tmp_path / "label" / "fixed_peak_1"
    run_dir.mkdir(parents=True)
    write_config(run_dir, _config(network, routes))
    return run_dir.parent


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"policy": "conditional"},
        {"demand": "normal", "seed": 2},
        {"overrides": ["simulation.backend=libsumo"]},
        {"overrides": ["simulation.sumo_binary=sumo-gui"]},
    ],
)
def test_runs_of_the_same_setup_share_a_label(
    network: NetworkConfig, routes: Path, label_dir: Path, changes: dict[str, Any]
) -> None:
    check_label(label_dir, _config(network, routes, **changes))


@pytest.mark.parametrize(
    "changes, message",
    [
        (
            {"overrides": ["conditional.delay_threshold_s=60"], "seed": 2},
            r"conditional.delay_threshold_s: 30.0 -> 60.0",
        ),
        ({"overrides": ["demand.low.car_scale=0.2"]}, r"demand.low.car_scale: 0.24 -> 0.2"),
        ({"end_s": 600.0}, r"network.end_s: 1800.0 -> 600.0"),
        ({"groups": ()}, r"network.controlled_groups: \['J1', 'J2', 'J3'\] -> \[\]"),
        ({"sumo_version": "1.29.0"}, r"network.sumo_version: 1.28.0 -> 1.29.0"),
    ],
)
def test_another_setup_needs_another_label(
    network: NetworkConfig, routes: Path, label_dir: Path, changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ConfigError, match=f"(?s){message}.*--label"):
        check_label(label_dir, _config(network, routes, **changes))


def test_changed_input_files_need_another_label(
    network: NetworkConfig, routes: Path, label_dir: Path, tmp_path: Path
) -> None:
    signals = tmp_path / "signals.yaml"
    signals.write_text("other", encoding="utf-8")
    with pytest.raises(ConfigError, match="network.files"):
        check_label(label_dir, _config(network, routes, signals_file=signals))

    routes.write_text("<routes><!-- changed --></routes>", encoding="utf-8")
    with pytest.raises(ConfigError, match="run.files"):  # S0 and S1 would see other traffic
        check_label(label_dir, _config(network, routes, policy="bus_priority"))
    check_label(label_dir, _config(network, routes, seed=2))  # each seed may have its own file


def test_saved_settings_can_be_loaded_again(label_dir: Path) -> None:
    assert load_scenario_config(label_dir / "fixed_peak_1" / CONFIG_FILE) == SCENARIO
