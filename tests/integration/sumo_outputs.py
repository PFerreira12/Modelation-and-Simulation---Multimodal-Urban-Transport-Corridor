"""Helpers to compare SUMO output files in tests."""

from __future__ import annotations

import re
from pathlib import Path


def trips_xml(path: Path) -> str:
    """Return a tripinfo file without its comments (SUMO writes a dated header comment).

    Args:
        path: ``tripinfo.xml`` of a run.

    Returns:
        The file content without comments.
    """
    text = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
    assert "<tripinfo " in text, f"no trips in {path}"
    return text
