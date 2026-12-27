"""Paired congestion study at 30 seeds per car scale and policy."""

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

from analysis.volume import collect_jobs, totals
from experiments.run_high_demand import DEFAULT_OUT, SCALES, SEEDS, plan, reused
from experiments.run_volume import DEFAULT_OUT as VOLUME

OUT = Path("results/processed/high_demand")
METRICS = (
    "all_person_time_s", "bus_person_time_s", "car_person_time_s",
    "bus_time_loss_s", "car_time_loss_s", "stop_delay_s", "stop_late_pct",
    "main_queue", "side_queue", "g17_side_queue", "mean_halting",
    "hour_priorities", "efficiency",
)


def queue_metrics(path):
    """For each approach-minute take the largest lane mean, never the sum."""
    sensors = {e.attrib["id"] for e in ET.parse(path / "detectors.add.xml").iter("laneAreaDetector")}
    minutes = range(900, 4500, 60)
    observed = set()
    busiest = {}
    for item in ET.parse(path / "detectors.xml").iter("interval"):
        a = item.attrib
        start = float(a["begin"])
        if start < 900:
            continue
        name = a["id"]
        key = (name, start)
        if (start not in minutes or float(a["end"]) != start + 60 or
                name not in sensors or key in observed):
            raise ValueError(f"Bad detector interval {key} in {path}")
        observed.add(key)
        group, side, arm, _ = name.split("_")
        approach = (group, side, arm, start)
        value = float(a["jamLengthInVehiclesSum"]) / 120
        busiest[approach] = max(busiest.get(approach, 0), value)
    if len(observed) != len(sensors) * len(minutes):
        raise ValueError(f"Incomplete detector data in {path}")

    def average(side, group=None):
        values = [q for (g, s, _, _), q in busiest.items() if s == side and (not group or g == group)]
        if not values:
            raise ValueError(f"Missing {group} {side} detectors in {path}")
        return np.mean(values)

    return dict(main_queue=average("main"), side_queue=average("side"),
                g17_side_queue=average("side", "G17"))


def extra_metrics(path):
    log = pd.read_csv(path / "policy_log.csv")
    active = log[log.event.isin(["granted", "clipped"])]
    stops = pd.read_csv(path / "bus_stops.csv")
    delays = stops.loc[stops.arrival_s >= 900, "schedule_delay_s"]
    if delays.empty or not np.isfinite(delays).all():
        raise ValueError(f"Missing reference times in {path}")
    return dict(**queue_metrics(path), hour_priorities=(active.time_s >= 900).sum(),
                logged_priorities=len(active), stop_visits=len(delays),
                stop_delay_s=delays.mean(), stop_late_pct=100 * (delays > 30).mean())


def collect(previous, trials):
    def source(label, seed):
        return previous if reused(label, seed) else trials

    data = collect_jobs(plan(include_reused=True), SCALES, source, extra_metrics)
    if (data.logged_priorities != data.priorities).any():
        raise ValueError("Priority counts differ from the run metadata")
    return data


def summarize_delta(delta, clean):
    """Student interval on run differences, one value per matched seed."""
    if len(delta) < 2 or not np.isfinite(delta).all():
        raise ValueError("Missing or invalid differences")
    mean = delta.mean()
    margin = t.ppf(.975, len(delta) - 1) * delta.sem()
    return dict(n=len(delta), mean=mean, lower=mean-margin, upper=mean+margin,
                median=delta.median(), positive=(delta > 0).sum(),
                clean_n=clean.sum(), clean_mean=delta[clean].mean())


def compare(data):
    """Positive favours the named policy. Efficiency uses a common S0 population."""
    rows, efficiencies = [], []
    for scale, sample in data.groupby("car_scale"):
        groups = {p: g.set_index("seed").sort_index() for p, g in sample.groupby("policy")}
        if any(list(g.index) != list(SEEDS) for g in groups.values()):
            raise ValueError("Expected seeds 1 through 30 for every group")
        fixed = groups["fixed"]
        people = fixed.bus_people + fixed.car_people
        for policy in ("bus_priority", "conditional"):
            trial = groups[policy]
            if (trial.hour_priorities <= 0).any():
                raise ValueError("Undefined efficiency without activations")
            saved = fixed.all_person_time_s - trial.all_person_time_s
            trial["efficiency"] = saved * people / (60 * trial.hour_priorities)
            for seed, value in trial.efficiency.items():
                efficiencies.append(dict(car_scale=scale, policy=policy, seed=seed,
                                         person_min_per_activation=value))
        for ref, policy in [("fixed", "bus_priority"), ("fixed", "conditional"),
                            ("conditional", "bus_priority")]:
            base, trial = groups[ref], groups[policy]
            clean = (base.teleports == 0) & (trial.teleports == 0)
            for metric in METRICS:
                if metric == "efficiency":
                    if ref == "fixed":
                        continue
                    delta = trial.efficiency - base.efficiency
                    clean = clean & (fixed.teleports == 0)
                else:
                    delta = base[metric] - trial[metric]
                row = dict(car_scale=scale, reference=ref, policy=policy, metric=metric,
                           **summarize_delta(delta, clean))
                if metric == "all_person_time_s" and ref == "conditional":
                    # Four direct tests for a possible policy crossover.
                    margin = t.ppf(1 - .05 / (2 * len(SCALES)), len(delta)-1) * delta.sem()
                    row.update(family_lower=delta.mean()-margin, family_upper=delta.mean()+margin)
                    fresh = summarize_delta(delta.loc[11:], clean.loc[11:])
                    row.update({f"fresh_{k}": v for k, v in fresh.items()})
                rows.append(row)
    return pd.DataFrame(rows), pd.DataFrame(efficiencies)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--volume", type=Path, default=VOLUME)
    parser.add_argument("--trials", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    runs = collect(args.volume, args.trials)
    comparisons, efficiency = compare(runs)
    keys = ["car_scale", "policy"]
    metrics = ["hour_priorities", "stop_delay_s", "stop_late_pct", "main_queue",
               "side_queue", "g17_side_queue", "bus_person_time_s", "car_person_time_s",
               "bus_time_loss_s", "car_time_loss_s"]
    groups = totals(runs).join(runs.groupby(keys)[metrics].mean(), on=keys)
    groups = groups.join(efficiency.groupby(keys).person_min_per_activation.mean(), on=keys)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, frame in [("runs", runs), ("comparison", comparisons), ("groups", groups),
                        ("efficiency", efficiency)]:
        frame.to_csv(args.out / f"{name}.csv", index=False, float_format="%.6f")
    from analysis.high_demand_plot import figure

    figure(comparisons, groups, args.out)


if __name__ == "__main__":
    main()
