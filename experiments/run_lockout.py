"""Run peak-hour lockout sensitivity trials, reusing 90 s from the baseline."""

from pathlib import Path

from experiments.run_baseline import command, run_batch

DEFAULT_OUT = Path("results/raw/lockout")
POLICIES = ("bus_priority", "conditional")
INTERVALS = {"lockout0": 0, "lockout45": 45, "lockout180": 180}


def plan():
    for seed in range(1, 11):
        for label in INTERVALS:
            for policy in POLICIES:
                yield label, policy, "peak", seed


def lockout_command(out, label, policy, demand, seed):
    return command(out, label, policy, demand, seed) + [
        "--set", f"safety.lockout_s={INTERVALS[label]}",
    ]


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), lockout_command)
