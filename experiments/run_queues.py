"""Cross S2 queue eligibility and initial delay at two high car volumes."""

from pathlib import Path

from experiments.run_baseline import command, run_batch
from experiments.run_high_demand import SEEDS, prepare

DEFAULT_OUT = Path("results/raw/queues")
SETUPS = {
    f"cars{pct}_q{int(queue)}_d{int(delay)}": (pct / 100, queue, delay)
    for pct in (45, 50) for queue in (True, False) for delay in (True, False)
    if not (queue and delay)
}


def plan():
    for seed in SEEDS:
        for label in SETUPS:
            yield label, "conditional", "peak", seed


def queue_command(out, label, policy, demand, seed):
    scale, queue, delay = SETUPS[label]
    args = command(out, label, policy, demand, seed)
    args += ["--set", f"demand.peak.car_scale={scale}"]
    if not queue:
        args += ["--set", "conditional.use_queue=false"]
    if not delay:
        args += ["--set", "demand.peak.initial_delay_s=off"]
    return args


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), queue_command, prepare=prepare)
