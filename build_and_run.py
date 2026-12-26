"""How-to Build & Run: check the environment, build the demand, run S0, S1 and S2, show a summary.

Create the environment once, then start this file from any folder (Windows, Linux or macOS)::

    conda env create -f environment.yml
    conda activate ms-corridor
    python build_and_run.py

It takes about half a minute. The three runs are short (30 simulated minutes, one seed), so they
show that everything works; they are not results. They are written to
``results/raw/boavista/quick_check/``, which is emptied first. See docs/how_to_build_and_run.md.

Only the standard library is used here, so that a missing package is reported and not a crash.
"""

from __future__ import annotations

import csv
import re
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
ENVIRONMENT_FILE = REPO_ROOT / "environment.yml"
LABEL = "quick_check"
OUT_DIR = REPO_ROOT / "results" / "raw"
LABEL_DIR = OUT_DIR / "boavista" / LABEL
END_S = "1800"  # 900 s of warm-up and 900 s that count in the summary
POLICIES = {"fixed": "S0", "bus_priority": "S1", "conditional": "S2"}
COLUMNS = {
    "bus_time_loss_s": "bus time loss (s)",
    "car_time_loss_s": "car time loss (s)",
    "priorities": "priorities",
    "teleports": "teleports",
    "signals_safe": "signals safe",
}


def environment_problems() -> list[str]:
    """Compare Python and the installed packages with ``environment.yml``.

    Returns:
        One line per difference; empty if everything matches.
    """
    text = ENVIRONMENT_FILE.read_text(encoding="utf-8")
    problems = []
    python = re.search(r"- python=(\S+)", text).group(1)
    found = f"{sys.version_info.major}.{sys.version_info.minor}"
    if found != python:
        problems.append(f"Python is {found}, expected {python}")
    for package, expected in re.findall(r"- (\S+)==(\S+)", text):
        try:
            found = metadata.version(package)
        except metadata.PackageNotFoundError:
            found = "missing"
        if found != expected:
            problems.append(f"{package} is {found}, expected {expected}")
    return problems


def run_module(module: str, *arguments: str) -> None:
    """Run one module of the project; its log is shown only if it fails.

    Args:
        module: Module name, for example ``"src.simulation.run"``.
        arguments: Its command-line arguments.

    Raises:
        SystemExit: If the module fails.
    """
    command = [sys.executable, "-m", module, *arguments]
    result = subprocess.run(
        command, cwd=REPO_ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    if result.returncode != 0:
        print(result.stdout.decode(errors="replace"))
        raise SystemExit(f"FAILED: python {' '.join(command[1:])}")


def print_summary() -> None:
    """Print the summary of the three runs, one line per policy."""
    with (LABEL_DIR / "summary.csv").open(encoding="utf-8", newline="") as handle:
        rows = {row["policy"]: row for row in csv.DictReader(handle)}
    print("policy           " + "".join(f"{title:>20}" for title in COLUMNS.values()))
    for policy, name in POLICIES.items():
        cells = "".join(f"{rows[policy][column]:>20}" for column in COLUMNS)
        print(f"{name} {policy:<14}{cells}")


def main() -> int:
    """Run every step and stop at the first problem.

    Returns:
        Process exit code (0 on success).
    """
    print("1/4 Checking the environment")
    problems = environment_problems()
    if problems:
        print("\n".join(f"  {problem}" for problem in problems))
        print("Create the environment:  conda env create -f environment.yml")
        print("or update it:            conda env update -f environment.yml --prune")
        print("then activate it:        conda activate ms-corridor")
        return 1

    print("2/4 Building the demand and the timetable")
    run_module("src.simulation.build_demand", "--network", "boavista")

    shutil.rmtree(LABEL_DIR, ignore_errors=True)  # may hold runs with older settings
    for policy, name in POLICIES.items():
        print(f"3/4 Running {name} ({policy}), peak demand, seed 1", flush=True)
        run_module(
            "src.simulation.run",
            *("--policy", policy, "--demand", "peak", "--seed", "1"),
            *("--network", "boavista", "--end", END_S, "--label", LABEL, "--out", str(OUT_DIR)),
            *("--set", "simulation.backend=libsumo"),
        )

    print("4/4 Summary")
    run_module("src.simulation.summarise", str(LABEL_DIR))
    print_summary()
    print(f"\nEverything works. Short test runs, not results. Files: {LABEL_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
