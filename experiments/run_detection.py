"""Run peak-hour detection sensitivity trials, reusing 20 s from the baseline."""

from pathlib import Path

from experiments.run_baseline import command, run_batch

DEFAULT_OUT = Path("results/raw/detection")
POLICIES = ("bus_priority", "conditional")
LIMITS = {f"detection{limit}": limit for limit in (10, 15, 30)}


def plan():
    for seed in range(1, 11):
        for label in LIMITS:
            for policy in POLICIES:
                yield label, policy, "peak", seed


def detection_command(out, label, policy, demand, seed):
    return command(out, label, policy, demand, seed) + [
        "--set", f"detection.detection_eta_s={LIMITS[label]}",
    ]


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), detection_command)
