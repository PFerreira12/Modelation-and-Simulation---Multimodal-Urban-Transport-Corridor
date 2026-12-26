"""Tests of the run summary on small hand-written runs (no SUMO needed)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from src.model.config import ConfigError
from src.simulation.summarise import SUMMARY_FILE, main, summarise

TRIPS = """<tripinfos>
  <tripinfo id="early" vType="car" depart="899.5" timeLoss="999" duration="999"/>
  <tripinfo id="c1" vType="car" depart="900" timeLoss="10" duration="100"/>
  <tripinfo id="c2" vType="car" depart="1000" timeLoss="20" duration="200"/>
  <tripinfo id="b1" vType="bus" depart="950" timeLoss="50" duration="300"/>
</tripinfos>"""


def _run(folder: Path, *, seed: int, sumo: str = "1.28.0", trips: str = TRIPS) -> Path:
    run_dir = folder / f"fixed_peak_{seed}"
    run_dir.mkdir(parents=True)
    (run_dir / "tripinfo.xml").write_text(trips, encoding="utf-8")
    (run_dir / "statistics.xml").write_text('<s><teleports total="2"/></s>', encoding="utf-8")
    (run_dir / "config_resolved.yaml").write_text(
        "network: {warm_up_s: 900.0, end_s: 4500.0, bus_vtypes: {bus: bus}, "
        f"sumo_version: {sumo}}}\n",
        encoding="utf-8",
    )
    meta = {
        "network": "net",
        "label": folder.name,
        "policy": "fixed",
        "demand": "peak",
        "seed": seed,
        "activations": {"G1": 3, "G2": 4},
        "signal_audit": {"main_side_green_s": 0.0, "short_clearances": 0},
        "git": {"commit": "abc", "dirty": False},
    }
    (run_dir / "run_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return run_dir


def test_one_row_per_run_without_the_warm_up(tmp_path: Path) -> None:
    _run(tmp_path / "a", seed=1)
    _run(tmp_path / "b", seed=2)
    assert main([str(tmp_path)]) == 0
    with (tmp_path / SUMMARY_FILE).open(encoding="utf-8", newline="") as handle:
        first, second = csv.DictReader(handle)
    assert (first["label"], first["seed"], second["label"], second["seed"]) == ("a", "1", "b", "2")
    assert (first["car_trips"], first["car_time_loss_s"], first["car_travel_time_s"]) == (
        "2",
        "15.0",
        "150.0",
    )
    assert (first["bus_trips"], first["bus_time_loss_s"]) == ("1", "50.0")
    assert (first["priorities"], first["teleports"], first["signals_safe"]) == ("7", "2", "True")


def test_unfinished_runs_are_left_out(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    _run(tmp_path / "a", seed=1)
    (_run(tmp_path / "a", seed=2) / "run_meta.json").unlink()
    assert [row["seed"] for row in summarise(tmp_path)] == [1]
    assert "did not finish" in caplog.text


def test_runs_of_different_sumo_versions_are_never_summarised_together(tmp_path: Path) -> None:
    _run(tmp_path / "a", seed=1)
    _run(tmp_path / "b", seed=1, sumo="1.29.0")
    with pytest.raises(ConfigError, match="1.28.0, 1.29.0"):
        summarise(tmp_path)
    assert len(summarise(tmp_path / "b")) == 1


def test_means_are_empty_without_trips_and_an_empty_folder_is_an_error(tmp_path: Path) -> None:
    _run(tmp_path / "a", seed=1, trips="<tripinfos/>")
    (row,) = summarise(tmp_path / "a")
    assert (row["bus_trips"], row["bus_time_loss_s"]) == (0, None)
    (tmp_path / "empty").mkdir()
    assert main([str(tmp_path / "empty")]) == 1
