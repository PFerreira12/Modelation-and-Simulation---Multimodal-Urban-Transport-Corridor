"""Verification of the queue measurement: live readings used by policies vs SUMO's detector file."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from src.integration.traci_adapter import TraciAdapter
from src.model.config import ScenarioConfig, load_network_config
from src.model.corridor_model import CorridorModel
from src.model.types import ApproachRole, PriorityRequest, Snapshot
from src.simulation.run import prepare_detectors
from src.simulation.sumo_command import DETECTORS_OUTPUT_FILE, build_sumo_command


class RecordingPolicy:
    """Fixed behaviour (no requests) that keeps every snapshot it sees."""

    def __init__(self) -> None:
        self.snapshots: list[Snapshot] = []

    def decide(self, snapshot: Snapshot) -> list[PriorityRequest]:
        self.snapshots.append(snapshot)
        return []


def test_live_cross_street_queues_match_detector_output(
    scenario: ScenarioConfig, tmp_path: Path
) -> None:
    network = load_network_config("toy", scenario.networks_dir)
    detector_ids, extra_files = prepare_detectors(network, scenario, tmp_path)
    command = build_sumo_command(
        network,
        demand="peak",
        seed=4,
        out_dir=tmp_path,
        sumo_binary=scenario.sumo_binary,
        end_s=900.0,
        extra_additional_files=extra_files,
    )
    policy = RecordingPolicy()
    with TraciAdapter(command, bus_vtypes=("bus",), detector_ids=detector_ids) as adapter:
        CorridorModel(
            adapter,
            policy,
            buses=network.buses,
            step_length_s=network.step_length_s,
            end_s=900.0,
            seed=4,
            safety=scenario.safety,
            approaches=network.approaches,
        ).run()

    # Cross approaches have one lane, so approach queue == detector reading.
    lane_of = {a.approach_id: a.detector_ids()[0] for a in network.approaches if len(a.lanes) == 1}
    period = scenario.queue.detector_period_s
    live_max: dict[tuple[str, int], int] = defaultdict(int)
    for snapshot in policy.snapshots[1:]:  # the snapshot at t=0 precedes the first step
        interval = math.floor((snapshot.time_s - network.step_length_s) / period)
        for approach in snapshot.approaches:
            if approach.role is ApproachRole.CROSS:
                key = (lane_of[approach.approach_id], interval)
                live_max[key] = max(live_max[key], approach.queue_veh)

    compared = 0
    for row in ET.parse(tmp_path / DETECTORS_OUTPUT_FILE).getroot().iter("interval"):
        key = (row.get("id"), int(float(row.get("begin")) // period))
        if key in live_max:
            assert live_max[key] == int(row.get("maxJamLengthInVehicles")), key
            compared += 1
    assert compared == 6 * int(900 // period)  # 6 cross approaches x 15 intervals
    assert max(live_max.values()) > 0  # queues actually formed
