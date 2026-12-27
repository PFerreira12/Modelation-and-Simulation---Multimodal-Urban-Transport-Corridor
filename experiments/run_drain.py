"""Follow the original peak demand beyond the cutoff until the network clears."""

from pathlib import Path

from experiments.run_baseline import POLICIES, command, run_batch
from src.model.config import load_network_config, load_scenario_config
from src.simulation.build_demand import build

DEFAULT_OUT = Path("results/raw/drain")
SCALES = {"cars40": .4, "cars50": .5}
END_S = 7200


def plan():
    for seed in range(1, 11):
        for label in SCALES:
            for policy in POLICIES:
                yield label, policy, "peak", seed


def drain_command(out, label, policy, demand, seed):
    return command(out, label, policy, demand, seed) + [
        "--set", f"demand.peak.car_scale={SCALES[label]}", "--end", str(END_S),
    ]


def prepare():
    scenario = load_scenario_config()
    network = load_network_config("boavista", scenario.networks_dir)
    build(network, sorted(SCALES.values()))


if __name__ == "__main__":
    run_batch(__doc__, DEFAULT_OUT, plan(), drain_command, prepare=prepare, end_s=END_S)
