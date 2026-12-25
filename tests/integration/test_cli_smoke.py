"""Smoke test of the run command for every policy (toy corridor, short horizon, under a minute).

Run it alone with ``python -m pytest tests/integration/test_cli_smoke.py`` to check an installation.
"""

from __future__ import annotations

import csv
import dataclasses
import json
from pathlib import Path

import pytest

from src.model.config import ScenarioConfig
from src.model.policies import POLICY_NAMES
from src.model.types import BusTripRecord, PolicyLogRecord, StopVisitRecord
from src.simulation.outputs import BUS_STOPS_FILE, BUS_TRIPS_FILE, POLICY_LOG_FILE, RUN_META_FILE
from src.simulation.run import main
from src.simulation.sumo_command import (
    DETECTORS_OUTPUT_FILE,
    STATISTICS_FILE,
    SUMMARY_FILE,
    TRIPINFO_FILE,
)

HORIZON_S = "400"  # long enough for buses to stop, request priority and leave


def _header(path: Path) -> list[str]:
    with path.open(encoding="utf-8", newline="") as handle:
        return next(csv.reader(handle))


@pytest.mark.parametrize("policy", POLICY_NAMES)
def test_run_command_writes_every_output_file(
    policy: str, scenario: ScenarioConfig, tmp_path: Path
) -> None:
    args = ["--policy", policy, "--demand", "normal", "--seed", "1", "--network", "toy"]
    assert main([*args, "--end", HORIZON_S, "--out", str(tmp_path)]) == 0

    run_dir = tmp_path / f"{policy}_normal_1"
    for name in (TRIPINFO_FILE, SUMMARY_FILE, STATISTICS_FILE, DETECTORS_OUTPUT_FILE):
        assert (run_dir / name).stat().st_size > 0, name
    for name, record_type in (
        (BUS_STOPS_FILE, StopVisitRecord),
        (BUS_TRIPS_FILE, BusTripRecord),
        (POLICY_LOG_FILE, PolicyLogRecord),
    ):
        assert _header(run_dir / name) == [f.name for f in dataclasses.fields(record_type)]
    meta = json.loads((run_dir / RUN_META_FILE).read_text(encoding="utf-8"))
    assert (meta["policy"], meta["demand"], meta["seed"], meta["end_s"]) == (
        policy,
        "normal",
        1,
        float(HORIZON_S),
    )
