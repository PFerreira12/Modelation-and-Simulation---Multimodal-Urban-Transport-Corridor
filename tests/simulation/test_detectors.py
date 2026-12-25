"""Tests for reading the sumocfg and generating the queue detector file (no SUMO binary needed)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from src.integration.sumocfg import sumocfg_files
from src.model.config import ApproachConfig, load_network_config, load_scenario_config
from src.model.types import ApproachRole


def test_sumocfg_files_are_resolved_against_the_sumocfg_folder() -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    (net_file,) = sumocfg_files(network.sumocfg, "net-file")
    assert net_file == network.sumocfg.parent / "toy.net.xml"
    assert [p.name for p in sumocfg_files(network.sumocfg, "additional-files")] == [
        "toy.stops.add.xml"
    ]
    assert sumocfg_files(network.sumocfg, "weight-files") == []


def test_detectors_end_at_the_stop_line_and_carry_the_queue_thresholds(tmp_path: Path) -> None:
    pytest.importorskip("sumolib", reason="sumolib is not installed.")
    from src.integration.detectors import write_detector_file

    scenario = load_scenario_config()
    network = load_network_config("toy", scenario.networks_dir)
    (net_file,) = sumocfg_files(network.sumocfg, "net-file")
    approaches = [
        ApproachConfig("J1_SB", "J1", ApproachRole.CROSS, ("N1_J1_0",), detector_length_m=80.0),
        ApproachConfig("long", "J1", ApproachRole.CROSS, ("S1_J1_0",), detector_length_m=500.0),
    ]
    ids = write_detector_file(
        tmp_path / "det.add.xml",
        approaches,
        net_file=net_file,
        queue=scenario.queue,
        output_file=tmp_path / "det.xml",
    )
    assert ids == ["e2_N1_J1_0", "e2_S1_J1_0"]
    tree = ET.parse(tmp_path / "det.add.xml")
    detectors = {d.get("id"): d for d in tree.iter("laneAreaDetector")}
    normal, clipped = detectors["e2_N1_J1_0"], detectors["e2_S1_J1_0"]
    assert float(normal.get("endPos")) - float(normal.get("pos")) == pytest.approx(80.0)
    assert float(clipped.get("pos")) == 0.0  # longer than the lane: covers the whole lane
    assert float(normal.get("speedThreshold")) == scenario.queue.halting_speed_mps
    assert float(normal.get("jamThreshold")) == scenario.queue.jam_gap_m
