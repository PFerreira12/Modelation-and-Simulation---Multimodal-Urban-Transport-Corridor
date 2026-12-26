"""Tests for the run entry point that do not need SUMO (input checks happen before it starts)."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from src.model.config import ConfigError, load_network_config, load_scenario_config
from src.simulation import run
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


RUN = ["--policy", "fixed", "--demand", "normal", "--seed", "1", "--network", "toy"]


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["--policy", "magic"], "invalid choice"),
        (["--set", "safety.lockout_s=5"], "need --label"),
        (["--set", "simulation.backend=libsumo", "--set", "safety.lockout_s=5"], "need --label"),
        (["--set", "simulation.networks_dir=elsewhere"], "need --label"),
        (["--end", "600"], "need --label"),
        (["--config", "other.yaml"], "need --label"),
        (["--label", "../elsewhere"], "use letters"),
        (["--label", ""], "use letters"),
        (["--label", "x", "--end", "0"], "positive"),
        (["--label", "x", "--end", "inf"], "positive"),
    ],
)
def test_cli_rejects_wrong_arguments(
    arguments: list[str], message: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        main([*RUN, "--out", str(tmp_path), *arguments])
    assert message in capsys.readouterr().err
    assert not any(tmp_path.iterdir())


def test_changing_only_how_sumo_is_started_needs_no_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    monkeypatch.setattr(run, "run_once", lambda **arguments: calls.append(arguments))
    for startup in ("simulation.backend=libsumo", "simulation.sumo_binary=sumo-gui"):
        assert main([*RUN, "--out", str(tmp_path), "--set", startup]) == 0
    assert [call["label"] for call in calls] == ["default", "default"]
    assert calls[0]["scenario"].backend == "libsumo"
    assert calls[1]["scenario"].sumo_binary == "sumo-gui"


def test_cli_reports_an_unsafe_setting_without_running(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    arguments = ["--out", str(tmp_path), "--label", "x", "--set", "safety.min_green_s=1"]
    assert main([*RUN, *arguments]) == 1
    assert "safety.min_green_s must be from 5 to 30" in caplog.text
    assert not any(tmp_path.iterdir())


def test_another_sumo_version_stops_the_run_unless_it_is_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(run, "installed_sumo_version", lambda backend, sumo_binary: "9.9.9")
    assert main([*RUN, "--out", str(tmp_path)]) == 1
    assert "SUMO 9.9.9 is installed" in caplog.text and "--any-sumo-version" in caplog.text
    assert not any(tmp_path.iterdir())
    caplog.clear()
    run.check_sumo_version("9.9.9", any_version=True)
    assert "Never mix" in caplog.text


def test_the_pinned_sumo_version_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run, "pinned_sumo_version", lambda: "9.9.9")
    run.check_sumo_version("9.9.9", any_version=False)
    with pytest.raises(ConfigError):
        run.check_sumo_version("9.9.8", any_version=False)
