"""Tests for reading the sumocfg and writing the queue detector file (no SUMO binary needed)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from src.integration.detectors import write_detector_file
from src.integration.sumocfg import sumocfg_files
from src.model.config import load_network_config, load_scenario_config
from src.model.signal_groups import QueueDetector


def test_sumocfg_files_are_resolved_against_the_sumocfg_folder() -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    (net_file,) = sumocfg_files(network.sumocfg, "net-file")
    assert net_file == network.sumocfg.parent / "toy.net.xml"
    assert [p.name for p in sumocfg_files(network.sumocfg, "additional-files")] == [
        "toy.stops.add.xml"
    ]
    assert sumocfg_files(network.sumocfg, "weight-files") == []


def test_detector_file_carries_the_layout_and_the_queue_thresholds(tmp_path: Path) -> None:
    queue = load_scenario_config().queue
    detector = QueueDetector("G1_side_1_lane1", ("up_1", "down_1"), start_m=12.5, length_m=150.0)
    write_detector_file(
        tmp_path / "det.add.xml", [detector], queue=queue, output_file=tmp_path / "det.xml"
    )
    (element,) = ET.parse(tmp_path / "det.add.xml").getroot()
    assert element.tag == "laneAreaDetector"
    assert (element.get("id"), element.get("lanes")) == ("G1_side_1_lane1", "up_1 down_1")
    assert float(element.get("pos")) == 12.5
    assert float(element.get("speedThreshold")) == queue.halting_speed_mps
    assert float(element.get("timeThreshold")) == queue.halting_time_s
    assert float(element.get("jamThreshold")) == queue.jam_gap_m
