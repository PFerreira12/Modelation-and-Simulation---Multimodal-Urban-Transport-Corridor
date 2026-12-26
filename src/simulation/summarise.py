"""One CSV row per finished run, to compare setups quickly.

Command::

    python -m src.simulation.summarise results/raw/boavista

It reads every run below the folder and writes ``summary.csv`` there. It gives means per run only;
confidence intervals and tests belong to the analysis. Column reference: docs/output_schema.md.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path
from statistics import fmean
from typing import Any

import yaml

from src.model.config import ConfigError, load_scenario_config
from src.simulation.outputs import CSV_DECIMALS, RUN_META_FILE
from src.simulation.run_folder import CONFIG_FILE
from src.simulation.sumo_command import STATISTICS_FILE, TRIPINFO_FILE

logger = logging.getLogger(__name__)

SUMMARY_FILE = "summary.csv"


def summarise_run(run_dir: Path) -> dict[str, Any]:
    """Summarise one finished run.

    Args:
        run_dir: Folder of the run.

    Returns:
        Column name -> value. Means are empty if no trip of that kind finished after the warm-up.
    """
    meta = json.loads((run_dir / RUN_META_FILE).read_text(encoding="utf-8"))
    network = yaml.safe_load((run_dir / CONFIG_FILE).read_text(encoding="utf-8"))["network"]
    trips = [
        trip
        for trip in ET.parse(run_dir / TRIPINFO_FILE).getroot().iter("tripinfo")
        if float(trip.get("depart")) >= network["warm_up_s"]
    ]
    buses = [trip for trip in trips if trip.get("vType") in network["bus_vtypes"]]
    cars = [trip for trip in trips if trip.get("vType") not in network["bus_vtypes"]]
    teleports = ET.parse(run_dir / STATISTICS_FILE).getroot().find("teleports")
    return {
        **{key: meta[key] for key in ("network", "label", "policy", "demand", "seed")},
        "bus_trips": len(buses),
        "bus_time_loss_s": _mean(buses, "timeLoss"),
        "bus_travel_time_s": _mean(buses, "duration"),
        "car_trips": len(cars),
        "car_time_loss_s": _mean(cars, "timeLoss"),
        "car_travel_time_s": _mean(cars, "duration"),
        "priorities": sum(meta["activations"].values()),
        "teleports": int(teleports.get("total")),
        "signals_safe": not any(meta["signal_audit"].values()),
        "end_s": network["end_s"],
        "sumo_version": network["sumo_version"],
        "git_commit": meta["git"]["commit"],
        "git_dirty": meta["git"]["dirty"],
    }


def summarise(folder: Path) -> list[dict[str, Any]]:
    """Summarise every finished run below a folder.

    Args:
        folder: Results root, network folder, label folder or run folder.

    Returns:
        One row per run, ordered by folder.

    Raises:
        ConfigError: If there is no finished run, or the runs used different SUMO versions.
    """
    rows = []
    for path in sorted(folder.rglob(CONFIG_FILE)):
        if (path.parent / RUN_META_FILE).is_file():
            rows.append(summarise_run(path.parent))
        else:
            logger.warning("Left out, the run did not finish: %s", path.parent)
    if not rows:
        raise ConfigError(f"No finished runs below {folder}")
    versions = sorted({row["sumo_version"] for row in rows})
    if len(versions) > 1:
        raise ConfigError(
            f"The runs below {folder} used different SUMO versions ({', '.join(versions)}) and "
            "cannot be compared. Summarise them separately."
        )
    return rows


def _mean(trips: Sequence[ET.Element], attribute: str) -> float | None:
    if not trips:
        return None
    return round(fmean(float(trip.get(attribute)) for trip in trips), CSV_DECIMALS)


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point; see the module docstring.

    Args:
        argv: Arguments without the program name; ``None`` reads ``sys.argv``.

    Returns:
        Process exit code (0 on success).
    """
    parser = argparse.ArgumentParser(description="Write one CSV row per finished run.")
    parser.add_argument(
        "folder", type=Path, nargs="?", help="folder with runs (default: from scenarios.yaml)"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    folder = args.folder or load_scenario_config().results_dir
    try:
        rows = summarise(folder)
    except ConfigError as error:
        logger.error("%s", error)
        return 1
    with (folder / SUMMARY_FILE).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    logger.info("Wrote %d runs to %s", len(rows), folder / SUMMARY_FILE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
