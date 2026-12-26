"""Generate the lane-area (E2) detector file that implements the project's queue definition.

One detector per monitored lane, as laid out in ``config/signals/<network>.yaml``. Thresholds come
from ``QueueSettings``. The file is written into the run folder, so the network folder is never
modified.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterable
from pathlib import Path

from src.model.config import QueueSettings
from src.model.signal_groups import QueueDetector


def write_detector_file(
    path: Path, detectors: Iterable[QueueDetector], *, queue: QueueSettings, output_file: Path
) -> None:
    """Write a SUMO additional file with the lane-area detectors.

    Args:
        path: Additional file to write.
        detectors: Detectors to define.
        queue: Halting and jam thresholds, and the output aggregation period.
        output_file: Detector output file SUMO will write (``detectors.xml``).
    """
    root = ET.Element("additional")
    for detector in detectors:
        ET.SubElement(
            root,
            "laneAreaDetector",
            id=detector.detector_id,
            lanes=" ".join(detector.lanes),
            pos=str(detector.start_m),  # without an end position it reaches the stop line
            period=str(queue.detector_period_s),
            timeThreshold=str(queue.halting_time_s),
            speedThreshold=str(queue.halting_speed_mps),
            jamThreshold=str(queue.jam_gap_m),
            file=str(output_file),
        )
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="UTF-8", xml_declaration=True)
