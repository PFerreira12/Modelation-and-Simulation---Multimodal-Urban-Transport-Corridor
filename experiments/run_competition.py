"""Run three alternatives to S2 delay-only competition at peak demand."""

from pathlib import Path

from experiments.run_baseline import command, run_batch

DEFAULT_OUT = Path("results/raw/competition")
RULES = ("delay_x_load", "first_come", "off")


def plan():
    for seed in range(1, 11):
        for rule in RULES:
            yield rule, "conditional", "peak", seed


def competition_command(out, label, policy, demand, seed):
    return command(out, label, policy, demand, seed) + [
        "--set", f"conditional.competition={label}",
    ]


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), competition_command)
