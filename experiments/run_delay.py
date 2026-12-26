"""Run S2 at four peak delay thresholds with and without initial delays."""

from pathlib import Path

from experiments.run_baseline import LEVELS, NO_DELAY, command, run_batch

DEFAULT_OUT = Path("results/raw/delay")
TRIALS = {
    f"delay{threshold}" + ("" if initial else f"_{NO_DELAY}"): (threshold, initial)
    for threshold in (0, 15, 60, 120)
    for initial in (True, False)
}


def plan():
    for seed in range(1, 11):
        for label in TRIALS:
            yield label, "conditional", "peak", seed


def delay_command(out, label, policy, demand, seed):
    threshold, initial = TRIALS[label]
    args = command(out, label, policy, demand, seed)
    args.extend(["--set", f"conditional.delay_threshold_s={threshold}"])
    if not initial:
        for level in LEVELS:
            args.extend(["--set", f"demand.{level}.initial_delay_s=off"])
    return args


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), delay_command)
