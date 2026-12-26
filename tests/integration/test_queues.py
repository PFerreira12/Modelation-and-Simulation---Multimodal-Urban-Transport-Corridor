"""Verification of the queue measurement: live readings used by policies vs SUMO's detector file."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import pytest

from src.integration.traci_adapter import TraciAdapter
from src.model.config import ScenarioConfig, load_network_config
from src.simulation.build_demand import route_file
from src.simulation.run import prepare_detectors
from src.simulation.sumo_command import DETECTORS_OUTPUT_FILE, build_sumo_command

END_S = 600.0


@pytest.mark.parametrize("network_name", ["toy", "boavista"])
def test_live_queues_match_detector_output(
    scenario: ScenarioConfig, tmp_path: Path, network_name: str
) -> None:
    """Per detector and interval, the live readings add up to SUMO's jamLengthInVehiclesSum."""
    network = load_network_config(network_name, scenario.networks_dir)
    detectors = [d for g in network.groups for a in g.approaches for d in a.detectors]
    command = build_sumo_command(
        network,
        route_file=route_file(network, scenario.demand["peak"], 4),
        seed=4,
        out_dir=tmp_path,
        sumo_binary=scenario.sumo_binary,
        end_s=END_S,
        extra_additional_files=prepare_detectors(detectors, scenario, tmp_path),
    )
    period = scenario.queue.detector_period_s
    live: dict[tuple[str, int], int] = defaultdict(int)
    detector_ids = [detector.detector_id for detector in detectors]
    with TraciAdapter(command, bus_vtypes=("bus",), detector_ids=detector_ids) as adapter:
        time_s = 0.0
        while time_s < END_S:
            interval = math.floor(time_s / period)  # the step that starts now
            time_s += network.step_length_s
            adapter.advance(time_s)
            for detector_id, queue_veh in adapter.observe().jam_veh.items():
                live[detector_id, interval] += queue_veh

    from_file = {
        (row.get("id"), int(float(row.get("begin")) // period)): float(
            row.get("jamLengthInVehiclesSum")
        )
        for row in ET.parse(tmp_path / DETECTORS_OUTPUT_FILE).getroot().iter("interval")
    }
    assert len(from_file) == len(detectors) * int(END_S // period)
    assert live == from_file
    assert max(live.values()) > 0  # queues actually formed
