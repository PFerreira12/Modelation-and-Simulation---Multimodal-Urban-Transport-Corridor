"""Complete 30 paired seeds at four high car scales, reusing 60 volume runs."""

from pathlib import Path

from experiments.run_baseline import POLICIES, command, run_batch
from experiments.run_volume import SCALES as PREVIOUS
from src.model.config import load_network_config, load_scenario_config
from src.simulation.build_demand import build

DEFAULT_OUT = Path("results/raw/high_demand")
SCALES = {"cars425": .425, "cars45": .45, "cars475": .475, "cars50": .50}
SEEDS = range(1, 31)


def reused(label, seed):
    return PREVIOUS.get(label) == SCALES[label] and seed <= 10


def plan(*, include_reused=False):
    for seed in SEEDS:
        for label in SCALES:
            if include_reused or not reused(label, seed):
                for policy in POLICIES:
                    yield label, policy, "peak", seed


def high_demand_command(out, label, policy, demand, seed):
    return command(out, label, policy, demand, seed) + [
        "--set", f"demand.peak.car_scale={SCALES[label]}",
    ]


def prepare():
    scenario = load_scenario_config()
    network = load_network_config("boavista", scenario.networks_dir)
    build(network, sorted(SCALES.values()))


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), high_demand_command, prepare=prepare)
