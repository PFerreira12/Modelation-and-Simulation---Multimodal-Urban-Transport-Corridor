"""Build interim Normal and Peak route files for Gabriel's network with his own route generator.

Until Pedro's demand generator exists, the route files for the real network are produced by
``gabriel_sumo_osm/sumo/tools/make_routes.py`` at one ``CAR_SCALE`` per demand level. That
script reads its inputs and writes ``boavista.rou.xml`` relative to its working directory, so it
is run in a temporary copy of its inputs: Gabriel's folder is never written.

Example::

    python -m src.simulation.interim_demand --scale normal=0.6 --scale peak=0.7

Output: ``data/demand/boavista/boavista_<level>.rou.xml`` plus ``manifest.json`` recording the
scales and the source, so every run can be traced back to its demand.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path

from src.model.config import REPO_ROOT

logger = logging.getLogger(__name__)

GABRIEL_SUMO_DIR = REPO_ROOT / "gabriel_sumo_osm" / "sumo"
GENERATOR = GABRIEL_SUMO_DIR / "tools" / "make_routes.py"
# Files make_routes.py reads, relative to its working directory.
GENERATOR_INPUTS = ("boavista.net.xml", "stops.add.xml", "tools/bus_ptlines_raw.rou.xml")
GENERATOR_OUTPUT = "boavista.rou.xml"
DEFAULT_OUT_DIR = REPO_ROOT / "data" / "demand" / "boavista"


def build_route_file(car_scale: float, out_file: Path) -> Path:
    """Run Gabriel's generator at one car scale and save its route file.

    Args:
        car_scale: Multiplier of Gabriel's assumed peak car demand (``CAR_SCALE``).
        out_file: Where to save the generated route file.

    Returns:
        ``out_file``.

    Raises:
        subprocess.CalledProcessError: If the generator fails.
    """
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for relative in GENERATOR_INPUTS:
            (work / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(GABRIEL_SUMO_DIR / relative, work / relative)
        subprocess.run(
            [sys.executable, str(GENERATOR), str(car_scale)],
            cwd=work,
            check=True,
            capture_output=True,
            text=True,
        )
        out_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(work / GENERATOR_OUTPUT, out_file)
    logger.info("CAR_SCALE %.2f -> %s", car_scale, out_file)
    return out_file


def build_all(scales: Mapping[str, float], out_dir: Path = DEFAULT_OUT_DIR) -> dict[str, Path]:
    """Build one route file per demand level and write ``manifest.json``.

    Args:
        scales: Demand level -> ``CAR_SCALE``.
        out_dir: Output folder.

    Returns:
        Demand level -> generated route file.
    """
    files = {
        level: build_route_file(scale, out_dir / f"boavista_{level}.rou.xml")
        for level, scale in scales.items()
    }
    manifest = {
        "generator": GENERATOR.relative_to(REPO_ROOT).as_posix(),
        "car_scale": dict(scales),
        "files": {level: path.name for level, path in files.items()},
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Interim demand (decision 2026-11-09); CAR_SCALE values TODO(source), question Q3.",
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return files


def _parse_scale(text: str) -> tuple[str, float]:
    level, _, value = text.partition("=")
    if not level or not value:
        raise argparse.ArgumentTypeError(f"expected LEVEL=SCALE, got {text!r}")
    return level, float(value)


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point; see the module docstring.

    Args:
        argv: Arguments without the program name; ``None`` reads ``sys.argv``.

    Returns:
        Process exit code (0 on success).
    """
    parser = argparse.ArgumentParser(description="Build interim demand for Gabriel's network.")
    parser.add_argument(
        "--scale", action="append", type=_parse_scale, required=True, help="LEVEL=CAR_SCALE"
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    build_all(dict(args.scale), args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
