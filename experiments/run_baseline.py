"""Reproduce the 120 Boavista runs from docs/ODD.md section 10."""

import argparse
import csv
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from src.simulation.summarise import summarise, SUMMARY_FILE

LEVELS = ("low", "normal", "peak")
POLICIES = ("fixed", "bus_priority", "conditional")
NO_DELAY = "no_initial_delay"
DEFAULT_OUT = Path("results/raw/baseline")


def plan():
    for seed in range(1, 11):
        for demand in LEVELS:
            for policy in POLICIES:
                yield "default", policy, demand, seed
            yield NO_DELAY, "conditional", demand, seed


def command(out, label, policy, demand, seed):
    args = [
        sys.executable, "-m", "src.simulation.run", "--network", "boavista",
        "--out", str(out), "--label", label, "--policy", policy,
        "--demand", demand, "--seed", str(seed), "--set", "simulation.backend=libsumo",
    ]
    if label == NO_DELAY:
        for level in LEVELS:
            args.extend(["--set", f"demand.{level}.initial_delay_s=off"])
    return args


def validate(rows, expected=None, *, end_s=4500):
    if expected is None:
        expected = set(plan())
    actual = {(r["label"], r["policy"], r["demand"], r["seed"]) for r in rows}
    if actual != expected or len(rows) != len(expected):
        raise ValueError("Missing, duplicate or unexpected runs")
    for row in rows:
        if (row["network"] != "boavista" or row["end_s"] != end_s
                or not row["signals_safe"] or not row["bus_trips"] or not row["car_trips"]):
            raise ValueError(f"Invalid baseline run: {row}")


def run_batch(description, default_out, jobs, make_command, *, prepare=None, end_s=4500):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--out", type=Path, default=default_out)
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if args.out.exists() and any(args.out.iterdir()):
        parser.error("Choose an empty --out directory to preserve previous results")
    if prepare is None:
        subprocess.run([sys.executable, "-m", "src.simulation.build_demand"], check=True)
    else:
        prepare()
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = list(jobs)
    # Each libsumo instance needs its own process. Threads only wait on the CLI.
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = {
            pool.submit(subprocess.run, make_command(args.out, *job), capture_output=True,
                        text=True, env={**os.environ, "OPENBLAS_NUM_THREADS": "1"}): job
            for job in jobs
        }
        try:
            for index, future in enumerate(as_completed(futures), 1):
                result = future.result()
                if result.returncode:
                    raise SystemExit(f"{futures[future]} failed\n{result.stdout}\n{result.stderr}")
                print(f"{index}/{len(jobs)}", *futures[future], flush=True)
        finally:
            for future in futures:
                future.cancel()

    rows = summarise(args.out)
    validate(rows, set(jobs), end_s=end_s)
    with (args.out / SUMMARY_FILE).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} runs, {sum(r['teleports'] for r in rows)} teleports")


def main():
    run_batch(__doc__, DEFAULT_OUT, plan(), command)


if __name__ == "__main__":
    main()
