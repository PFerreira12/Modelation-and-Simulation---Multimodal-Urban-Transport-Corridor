"""Read file references from a SUMO configuration (``.sumocfg``) without starting SUMO."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path


def sumocfg_files(sumocfg: Path, option: str) -> list[Path]:
    """Return the files listed under one option of a ``.sumocfg``, resolved like SUMO does.

    Args:
        sumocfg: SUMO configuration file.
        option: Option name, for example ``"net-file"`` or ``"additional-files"``.

    Returns:
        Absolute paths (relative entries are resolved against the sumocfg folder); empty if
        the option is not set.
    """
    element = ET.parse(sumocfg).getroot().find(f".//{option}")
    if element is None or not element.get("value"):
        return []
    names = [name for name in re.split(r"[,\s]+", element.get("value", "")) if name]
    return [(sumocfg.parent / name).resolve() for name in names]
