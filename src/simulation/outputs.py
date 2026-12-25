"""Writers for the files the Mesa layer adds to each run folder (schema: docs/output_schema.md)."""

from __future__ import annotations

import csv
import dataclasses
import json
import platform
import subprocess
from collections.abc import Sequence
from importlib import metadata
from pathlib import Path
from typing import Any

from src.model.config import REPO_ROOT

RUN_META_FILE = "run_meta.json"
BUS_STOPS_FILE = "bus_stops.csv"
BUS_TRIPS_FILE = "bus_trips.csv"
POLICY_LOG_FILE = "policy_log.csv"
CSV_DECIMALS = 3  # s and m to the millisecond / millimetre


def package_versions() -> dict[str, str]:
    """Return the versions of the packages that affect results.

    Returns:
        Mapping from package name to installed version (``"not installed"`` if absent).
    """
    versions = {"python": platform.python_version()}
    for package in ("mesa", "traci", "sumolib", "eclipse-sumo"):
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            versions[package] = "not installed"
    return versions


def git_state() -> dict[str, Any]:
    """Return the current commit hash and whether the working tree has uncommitted changes.

    Returns:
        ``{"commit": str | None, "dirty": bool | None}``; both ``None`` if git is unavailable.
    """
    try:
        commit = _git("rev-parse", "HEAD")
        dirty = bool(_git("status", "--porcelain"))
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "dirty": None}
    return {"commit": commit, "dirty": dirty}


def write_run_meta(out_dir: Path, meta: dict[str, Any]) -> Path:
    """Write ``run_meta.json`` into the run folder.

    Args:
        out_dir: Run folder.
        meta: JSON-serialisable metadata of the run.

    Returns:
        Path of the written file.
    """
    path = out_dir / RUN_META_FILE
    path.write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
    return path


def write_records(path: Path, record_type: type, records: Sequence[Any]) -> Path:
    """Write dataclass records as CSV, one column per field, in field order.

    The header is written even when there are no records, so the schema is always visible.
    ``None`` is written as an empty cell; floats are rounded to ``CSV_DECIMALS`` places (far below
    the 0.5 s step resolution) so the files stay easy to read.

    Args:
        path: Output CSV file.
        record_type: Dataclass type of the records (defines the columns).
        records: Records to write.

    Returns:
        Path of the written file.
    """
    columns = [field.name for field in dataclasses.fields(record_type)]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for record in records:
            writer.writerow(_cell(value) for value in dataclasses.astuple(record))
    return path


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, float):
        return round(value, CSV_DECIMALS)
    return value


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()
