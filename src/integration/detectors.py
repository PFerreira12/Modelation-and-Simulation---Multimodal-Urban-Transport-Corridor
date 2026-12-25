"""Generate the lane-area (E2) detector file that implements the project's queue definition.

One detector per monitored lane, ending at the stop line and reaching ``detector_length_m``
back (clipped to the lane length). Thresholds come from ``QueueSettings``. The file is written
into the run folder, so the network folder is never modified.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path

import sumolib

from src.model.config import ApproachConfig, QueueSettings

logger = logging.getLogger(__name__)


def write_detector_file(
    path: Path,
    approaches: Sequence[ApproachConfig],
    *,
    net_file: Path,
    queue: QueueSettings,
    output_file: Path,
) -> list[str]:
    """Write a SUMO additional file with one lane-area detector per approach lane.

    Args:
        path: Additional file to write.
        approaches: Monitored approaches.
        net_file: SUMO network, used to read lane lengths.
        queue: Halting and jam thresholds, and the output aggregation period.
        output_file: Detector output file SUMO will write (``detectors.xml``).

    Returns:
        IDs of the written detectors.

    Raises:
        KeyError: If a lane does not exist in the network.
    """
    net = sumolib.net.readNet(str(net_file))
    root = ET.Element("additional")
    detector_ids = []
    for approach in approaches:
        for lane_id, detector_id in zip(approach.lanes, approach.detector_ids()):
            length_m = net.getLane(lane_id).getLength()
            if approach.detector_length_m > length_m:
                logger.warning(
                    "Detector %s clipped to lane length %.1f m (asked %.1f m)",
                    detector_id,
                    length_m,
                    approach.detector_length_m,
                )
            ET.SubElement(
                root,
                "laneAreaDetector",
                id=detector_id,
                lane=lane_id,
                # Unrounded: SUMO rejects an end position beyond the lane length.
                pos=str(max(0.0, length_m - approach.detector_length_m)),
                endPos=str(length_m),
                period=str(queue.detector_period_s),
                timeThreshold=str(queue.halting_time_s),
                speedThreshold=str(queue.halting_speed_mps),
                jamThreshold=str(queue.jam_gap_m),
                file=str(output_file),
            )
            detector_ids.append(detector_id)
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="UTF-8", xml_declaration=True)
    return detector_ids
