"""Paired policy comparisons at fixed bus settings across eight car demand scales."""

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from analysis.paired import paired_stats
from analysis.passengers import CAR_OCCUPANCY, measure
from experiments.run_baseline import DEFAULT_OUT as BASELINE, POLICIES, validate
from experiments.run_volume import DEFAULT_OUT, REFERENCE, SCALES, plan
from src.model.config import REPO_ROOT
from src.simulation.build_demand import fingerprint
from src.simulation.summarise import summarise_run


def route_info(path):
    root = ET.parse(path)
    buses = [flow for flow in root.iter("flow") if flow.get("type") == "bus"]
    bus_routes = {flow.attrib["route"] for flow in buses}
    routes = [r for r in root.iter("route") if r.get("id") in bus_routes]
    if not buses or len(routes) != len(bus_routes):
        raise ValueError(f"Missing bus services in {path}")
    signature = tuple(ET.tostring(item).strip() for item in buses + routes)
    cars = [float(f.attrib["probability"]) for f in root.iter("flow")
            if f.get("type") == "car" and float(f.attrib["begin"]) == 900]
    if not cars:
        raise ValueError(f"No car flows in {path}")
    return signature, len(cars), sum(cars) * 3600


def traffic(path):
    stats = ET.parse(path / "statistics.xml")
    vehicles = stats.find("vehicles").attrib
    safety = stats.find("safety").attrib
    steps = ET.parse(path / "summary.xml").iter("step")
    data = np.array([(float(s.attrib["time"]), int(s.attrib["halting"]),
                      int(s.attrib["running"]), int(s.attrib["waiting"])) for s in steps])
    if not len(data) or not np.array_equal(data[:, 0], np.arange(0, 4500, .5)):
        raise ValueError(f"Incomplete network history in {path}")
    hour = data[data[:, 0] >= 900]
    return dict(mean_halting=hour[:, 1].mean(), mean_running=hour[:, 2].mean(),
                max_waiting=hour[:, 3].max(), running_end=int(vehicles["running"]),
                waiting_end=int(vehicles["waiting"]), collisions=int(safety["collisions"]),
                emergency_braking=int(safety["emergencyBraking"]))


def collect(baseline, trials):
    jobs = [("default", p, "peak", seed) for seed in range(1, 11) for p in POLICIES]
    jobs.extend(plan())

    def source(label, seed):
        return baseline if label == "default" else trials

    return collect_jobs(jobs, {"default": REFERENCE, **SCALES}, source)


def collect_jobs(jobs, scales, source_for, extra=None):
    """Check comparable inputs across batches, retaining one observation per run."""
    jobs = list(jobs)
    reference = bus_signature = None
    routes, rows, bus_draws = {}, [], {}
    for label, policy, demand, seed in jobs:
        root = source_for(label, seed)
        path = root / "boavista" / label / f"{policy}_{demand}_{seed}"
        cfg = yaml.safe_load((path / "config_resolved.yaml").read_text())
        scale = scales[label]
        if cfg["demand"]["peak"].pop("car_scale") != scale or cfg["network"]["warm_up_s"] != 900:
            raise ValueError(f"Wrong demand or warm-up in {path}")
        run = cfg.pop("run")
        files = run.pop("files")
        if run != dict(policy=policy, demand=demand, seed=seed):
            raise ValueError(f"Incorrect run in {path}")
        route, = [name for name in files if name.endswith(".rou.xml")]
        route_key = (route, files.pop(route))
        if scale not in routes:
            source = REPO_ROOT / route
            if fingerprint([source]) != route_key[1]:
                raise ValueError(f"Route file changed: {source}")
            signature, count, rate = route_info(source)
            if bus_signature is None:
                bus_signature = signature
            if signature != bus_signature:
                raise ValueError(f"Bus services changed at {scale}")
            routes[scale] = (route_key, count, rate)
        key, count, rate = routes[scale]
        if reference is None:
            reference = (cfg, files)
        if key != route_key or (cfg, files) != reference:
            raise ValueError(f"Unmatched settings, network or timetable in {path}")
        row = summarise_run(path)
        if (row["label"], row["policy"], row["demand"], row["seed"]) != (label, policy, demand, seed):
            raise ValueError(f"Unexpected metadata in {path}")
        buses = pd.read_csv(path / "bus_trips.csv")
        for bus in buses.itertuples():
            draw = (bus.initial_delay_s, bus.load_pax)
            if bus_draws.setdefault((seed, bus.bus_id), draw) != draw:
                raise ValueError(f"Bus assumptions changed for {bus.bus_id} in {path}")
        people = measure(path, CAR_OCCUPANCY)
        if any(people[k] != row[k] for k in ("bus_trips", "car_trips")):
            raise ValueError(f"Trip count mismatch in {path}")
        rows.append(dict(**row, car_scale=scale, car_routes=count, planned_cars_h=rate,
                         **traffic(path)) | people | (extra(path) if extra else {}))
    if len({key for key, _, _ in routes.values()}) != len(routes):
        raise ValueError("Two demand levels share a route file")
    validate(rows, set(jobs))
    return pd.DataFrame(rows)


def comparisons(runs):
    rows = []
    for scale, sample in runs.groupby("car_scale"):
        groups = {p: g.set_index("seed").sort_index() for p, g in sample.groupby("policy")}
        for base, policy in [("fixed", "bus_priority"), ("fixed", "conditional"),
                             ("conditional", "bus_priority")]:
            stats = paired_stats(groups[base], groups[policy])
            rows.append(dict(car_scale=scale, reference=base, policy=policy, **stats))
    return pd.DataFrame(rows)


def totals(runs):
    return runs.groupby(["car_scale", "policy"], as_index=False).agg(
        planned_cars_h=("planned_cars_h", "first"), car_routes=("car_routes", "first"),
        completed_cars=("car_trips", "mean"), completed_buses=("bus_trips", "mean"),
        person_time_s=("all_person_time_s", "mean"), median_person_time_s=("all_person_time_s", "median"),
        mean_priorities=("priorities", "mean"), mean_halting=("mean_halting", "mean"),
        mean_running=("mean_running", "mean"), max_waiting=("max_waiting", "max"),
        mean_running_end=("running_end", "mean"), mean_waiting_end=("waiting_end", "mean"),
        teleports=("teleports", "sum"), affected_seeds=("teleports", lambda s: (s > 0).sum()),
        collisions=("collisions", "sum"), emergency_braking=("emergency_braking", "sum"),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--trials", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=Path("results/processed/volume"))
    args = parser.parse_args()
    runs = collect(args.baseline, args.trials)
    table, groups = comparisons(runs), totals(runs)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, frame in [("runs", runs), ("comparison", table), ("groups", groups)]:
        frame.to_csv(args.out / f"{name}.csv", index=False, float_format="%.6f")
    from analysis.volume_plot import figure

    figure(table, groups, args.out)


if __name__ == "__main__":
    main()
