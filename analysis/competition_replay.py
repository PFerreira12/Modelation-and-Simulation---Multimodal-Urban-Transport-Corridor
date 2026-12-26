"""Replay the ten delay-only seeds and score all rules on identical bus states."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd

from experiments.run_baseline import DEFAULT_OUT as BASELINE
from experiments.run_competition import RULES
from src.model.policies import competition, conditional
from src.simulation.run import main as simulate


def winner(request):
    if request is None or (request.rival and not request.rival.won):
        return None
    return request.bus_id


def replay(job):
    seed, baseline = job
    encounters = {}

    def observe(candidates, rule):
        request = competition.choose(candidates, rule)
        if request is None or request.rival is None:
            return request
        # The same buses may be compared repeatedly in successive half-second steps.
        buses = "|".join(sorted(c.bus.bus_id for c in candidates))
        key = (request.group_id, buses)
        a = winner(request)
        for name in RULES:
            b = winner(competition.choose(candidates, competition.RULES[name]))
            row = encounters.setdefault((*key, name), dict(
                seed=seed, group_id=key[0], buses=buses, rule=name, steps=0,
                different_bus=False, blocked=False, unblocked=False,
            ))
            row["steps"] += 1
            row["different_bus"] |= a is not None and b is not None and a != b
            row["blocked"] |= a is not None and b is None
            row["unblocked"] |= a is None and b is not None
        return request

    with TemporaryDirectory() as tmp, patch.object(conditional, "choose", observe):
        args = ["--network", "boavista", "--policy", "conditional", "--demand", "peak",
                "--seed", str(seed), "--out", tmp, "--set", "simulation.backend=libsumo"]
        if simulate(args) != 0:
            raise RuntimeError(f"Replay failed for seed {seed}")
        folder = Path("boavista/default") / f"conditional_peak_{seed}"
        for file in ("policy_log.csv", "bus_trips.csv", "config_resolved.yaml"):
            if (Path(tmp) / folder / file).read_bytes() != (baseline / folder / file).read_bytes():
                raise ValueError(f"Replay diverged for seed {seed} in {file}")
    return list(encounters.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--out", type=Path, default=Path("results/processed/competition"))
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.jobs) as pool:
        results = pool.map(replay, [(seed, args.baseline) for seed in range(1, 11)])
        rows = [row for group in results for row in group]
    args.out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(args.out / "encounters.csv", index=False)


if __name__ == "__main__":
    main()
