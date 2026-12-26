"""Shared checks and paired comparisons for peak S1/S2 experiments."""

import pandas as pd
import yaml

from analysis.paired import paired_stats
from analysis.passengers import CAR_OCCUPANCY, measure
from experiments.run_baseline import validate
from src.simulation.summarise import summarise_run

POLICIES = ("bus_priority", "conditional")


def collect_peak(baseline, trials, jobs, setting, values, default, extra=None, *, section="safety"):
    jobs = list(jobs)
    rows = []
    references = {}
    controls = [("default", p, "peak", s) for s in range(1, 11) for p in ("fixed", *POLICIES)]
    for label, policy, demand, seed in [*controls, *jobs]:
        root = baseline if label == "default" else trials
        path = root / "boavista" / label / f"{policy}_{demand}_{seed}"
        cfg = yaml.safe_load((path / "config_resolved.yaml").read_text())
        interval = cfg[section].pop(setting)
        if interval != values.get(label, default) or cfg["network"]["warm_up_s"] != 900:
            raise ValueError(f"Incorrect parameter or warm-up in {path}")
        if cfg["run"].pop("policy") != policy or cfg != references.setdefault(seed, cfg):
            raise ValueError(f"Unpaired configuration or input files in {path}")
        row = summarise_run(path)
        if (row["label"], row["policy"], row["demand"], row["seed"]) != (label, policy, demand, seed):
            raise ValueError(f"Unexpected metadata in {path}")
        stats = measure(path, CAR_OCCUPANCY)
        if any(stats[k] != row[k] for k in ("bus_trips", "car_trips")):
            raise ValueError(f"Inconsistent trip counts in {path}")
        if extra:
            stats.update(extra(path, interval, row["priorities"]))
        rows.append({**row, **stats, setting: values.get(label, default)})
    validate(rows, set(controls).union(jobs))
    return pd.DataFrame(rows)


def compare_peak(runs, setting, default, extra_pair=None):
    groups = {(p, t): g.set_index("seed").sort_index()
              for (p, t), g in runs.groupby(["policy", setting])}
    results = []
    for (policy, interval), group in groups.items():
        if policy == "fixed":
            continue
        refs = [("fixed", default), (policy, default)]
        if extra_pair and interval == extra_pair[0]:
            refs.append((policy, extra_pair[1]))
        if policy == "bus_priority":
            refs.append(("conditional", interval))
        for ref, seconds in refs:
            base = groups[ref, seconds]
            row = dict({"policy": policy, setting: interval}, reference=ref, reference_s=seconds,
                       priorities=group.priorities.mean(), teleports=group.teleports.sum())
            row.update(paired_stats(base, group))
            results.append(row)
    return pd.DataFrame(results)
