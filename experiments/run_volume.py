"""Vary only car demand, retaining peak bus settings and reusing scale 0.40."""

from pathlib import Path

from experiments.run_baseline import POLICIES, command, run_batch
from src.model.config import load_network_config, load_scenario_config
from src.simulation.build_demand import build

DEFAULT_OUT = Path("results/raw/volume")
SCALES = {f"cars{pct}": pct / 100 for pct in (20, 24, 28, 32, 36, 45, 50)}
REFERENCE = 0.40


def plan():
    for seed in range(1, 11):
        for label in SCALES:
            for policy in POLICIES:
                yield label, policy, "peak", seed


def volume_command(out, label, policy, demand, seed):
    return command(out, label, policy, demand, seed) + [
        "--set", f"demand.peak.car_scale={SCALES[label]}",
    ]


def prepare():
    scenario = load_scenario_config()
    network = load_network_config("boavista", scenario.networks_dir)
    build(network, sorted([REFERENCE, *SCALES.values()]))


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), volume_command, prepare=prepare)
