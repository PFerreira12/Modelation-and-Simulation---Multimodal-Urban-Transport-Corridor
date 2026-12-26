"""Safety of the real network under S1, read from SUMO's own record of the signals."""

from __future__ import annotations

import csv
import dataclasses
import json
from pathlib import Path

import pytest

from src.model.config import RANGES, SafetyParams, ScenarioConfig, load_network_config
from src.simulation.outputs import POLICY_LOG_FILE, RUN_META_FILE
from src.simulation.run import UnsafeSignalsError, run_once
from src.simulation.signal_audit import SignalAudit


def _run(scenario: ScenarioConfig, out_root: Path, end_s: float) -> Path:
    return run_once(
        policy_name="bus_priority",
        demand="peak",
        seed=1,
        network=load_network_config("boavista", scenario.networks_dir),
        scenario=scenario,
        out_root=out_root,
        end_s=end_s,
    )


def test_bus_priority_on_the_real_network_never_creates_unsafe_signals(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    # The loosest settings that are accepted: many more interventions than in a normal run.
    limits = RANGES["safety"]
    loosest = SafetyParams(
        min_green_s=limits["min_green_s"][0],
        max_extension_s=limits["max_extension_s"][1],
        max_cross_red_s=limits["max_cross_red_s"][1],
        lockout_s=limits["lockout_s"][0],
        cycle_recovery=True,
    )
    detection = dataclasses.replace(
        scenario.detection, detection_eta_s=RANGES["detection"]["detection_eta_s"][1]
    )
    busy = dataclasses.replace(scenario, safety=loosest, detection=detection)
    run_dir = _run(busy, tmp_path, end_s=1800.0)
    meta = json.loads((run_dir / RUN_META_FILE).read_text(encoding="utf-8"))
    assert SignalAudit(**meta["signal_audit"]) == SignalAudit()
    with (run_dir / POLICY_LOG_FILE).open(encoding="utf-8", newline="") as handle:
        kinds = [row["request_kind"] for row in csv.DictReader(handle) if row["event"] == "granted"]
    assert {"extend_green", "early_green"} <= set(kinds)


def test_commanding_only_one_light_of_a_group_is_caught_by_the_audit(
    scenario: ScenarioConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.integration.traci_adapter import TraciAdapter

    apply = TraciAdapter.apply
    monkeypatch.setattr(TraciAdapter, "apply", lambda self, commands: apply(self, commands[:1]))
    with pytest.raises(UnsafeSignalsError):
        _run(scenario, tmp_path, end_s=900.0)
