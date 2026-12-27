"""Validate preselected settings on fresh seeds at the original 0.40 peak scale."""

from pathlib import Path

from experiments.run_baseline import command, run_batch

DEFAULT_OUT = Path("results/raw/combinations")
SEEDS = range(31, 61)
# Name -> policy, lockout, delay threshold. The threshold is unused in S0/S1.
SETUPS = {
    "S0": ("fixed", 90, 30),
    "S1": ("bus_priority", 90, 30),
    "S1_0": ("bus_priority", 0, 30),
    "S2": ("conditional", 90, 30),
    "S2_45_30": ("conditional", 45, 30),
    "S2_90_15": ("conditional", 90, 15),
    "S2_45_15": ("conditional", 45, 15),
}


def plan():
    for seed in SEEDS:
        for label, (policy, _, _) in SETUPS.items():
            yield label, policy, "peak", seed


def combined_command(out, label, policy, demand, seed):
    _, interval, delay = SETUPS[label]
    return command(out, label, policy, demand, seed) + [
        "--set", f"safety.lockout_s={interval}",
        "--set", f"conditional.delay_threshold_s={delay}",
    ]


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), combined_command)
