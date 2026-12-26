"""Run peak-hour extension sensitivity trials, reusing 10 s from the baseline."""

from pathlib import Path

from experiments.run_baseline import command, run_batch

DEFAULT_OUT = Path("results/raw/extension")
POLICIES = ("bus_priority", "conditional")
LIMITS = {f"extension{limit}": limit for limit in (5, 15, 20)}


def plan():
    for seed in range(1, 11):
        for label in LIMITS:
            for policy in POLICIES:
                yield label, policy, "peak", seed


def extension_command(out, label, policy, demand, seed):
    return command(out, label, policy, demand, seed) + [
        "--set", f"safety.max_extension_s={LIMITS[label]}",
    ]


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), extension_command)
