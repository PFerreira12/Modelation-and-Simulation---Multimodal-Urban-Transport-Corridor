"""Check the experiment inventory against saved scenarios and paired inputs."""

import argparse
import json
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

import pandas as pd
import yaml

from experiments import (run_baseline, run_competition, run_delay, run_detection,
                         run_queues, run_combinations, run_drain,
                         run_extension, run_high_demand, run_lockout, run_volume)
from src.model.config import REPO_ROOT, load_scenario_config, scenario_settings
from src.simulation.build_demand import fingerprint

BATCHES = [
    (run_baseline, run_baseline.command),
    (run_lockout, run_lockout.lockout_command),
    (run_delay, run_delay.delay_command),
    (run_extension, run_extension.extension_command),
    (run_detection, run_detection.detection_command),
    (run_competition, run_competition.competition_command),
    (run_volume, run_volume.volume_command),
    (run_high_demand, run_high_demand.high_demand_command),
    (run_queues, run_queues.queue_command),
    (run_combinations, run_combinations.combined_command),
    (run_drain, run_drain.drain_command),
]


@lru_cache(maxsize=None)
def expected(overrides):
    return scenario_settings(load_scenario_config(overrides=overrides))


def audit(batches=BATCHES):
    frames, traffic, inputs = [], {}, {}
    network = None
    for module, command in batches:
        root = module.DEFAULT_OUT
        frame = pd.read_csv(root / "summary.csv")
        jobs = set(module.plan())
        run_baseline.validate(frame.to_dict("records"), jobs, end_s=getattr(module, "END_S", 4500))
        for row in frame.itertuples():
            job = (row.label, row.policy, row.demand, row.seed)
            folder = root / "boavista" / row.label / f"{row.policy}_{row.demand}_{row.seed}"
            args = command(root, *job)
            overrides = tuple(args[i + 1] for i, flag in enumerate(args) if flag == "--set")
            cfg = yaml.safe_load((folder / "config_resolved.yaml").read_text())
            meta = json.loads((folder / "run_meta.json").read_text())
            if any(meta["signal_audit"].values()) or tuple(meta[k] for k in
                    ("label", "policy", "demand", "seed")) != job:
                raise ValueError(f"Bad metadata or signal violation in {folder}")
            if cfg["network"]["end_s"] != row.end_s:
                raise ValueError(f"Unexpected horizon in {folder}")
            comparable = dict(cfg["network"], end_s=4500)
            if network is None:
                network = comparable
            if (comparable != network or network["sumo_version"] != row.sumo_version
                    or network["warm_up_s"] != 900
                    or network["step_length_s"] != .5):
                raise ValueError(f"Inconsistent network or SUMO version in {folder}")
            if any(cfg[k] != v for k, v in expected(overrides).items()):
                raise ValueError(f"Unexpected scenario in {folder}")
            files = cfg["run"]["files"]
            key = (cfg["demand"][row.demand]["car_scale"], row.seed)
            if traffic.setdefault(key, files) != files:
                raise ValueError(f"Unpaired route file or timetable in {folder}")
            for name, code in {**network["files"], **files}.items():
                if name not in inputs:
                    inputs[name] = fingerprint([REPO_ROOT / name])
                if inputs[name] != code:
                    raise ValueError(f"Changed input {name} in {folder}")
        frames.append(frame.assign(batch=root.name))
    return pd.concat(frames, ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results/processed/guide_audit"))
    args = parser.parse_args()
    runs = audit()
    args.out.mkdir(parents=True, exist_ok=True)
    inventory = runs.groupby("batch").agg(
        runs=("seed", "size"), seeds=("seed", "nunique"), signals_safe=("signals_safe", "all"),
        teleports=("teleports", "sum"), affected_runs=("teleports", lambda s: (s > 0).sum()),
        sumo_version=("sumo_version", "first"),
    )
    safety = []
    for r in runs.itertuples():
        path = Path("results/raw") / r.batch / "boavista" / r.label / f"{r.policy}_{r.demand}_{r.seed}"
        stats = ET.parse(path / "statistics.xml")
        if int(stats.find("teleports").get("total")) != r.teleports:
            raise ValueError(f"Inconsistent teleport count in {path}")
        safety.append(dict(batch=r.batch, **{k: int(v) for k, v in stats.find("safety").items()}))
    inventory = inventory.join(pd.DataFrame(safety).groupby("batch").sum())
    inventory.to_csv(args.out / "inventory.csv")
    runs.loc[runs.teleports > 0].to_csv(args.out / "teleports.csv", index=False)
    grouped = runs.groupby(["batch", "label", "demand", "policy"])
    grouped.agg(bus_loss_mean=("bus_time_loss_s", "mean"), bus_loss_median=("bus_time_loss_s", "median"),
                car_loss_mean=("car_time_loss_s", "mean"), car_loss_median=("car_time_loss_s", "median"),
                teleports=("teleports", "sum")).to_csv(args.out / "medians.csv")
    print(inventory.to_string())


if __name__ == "__main__":
    main()
