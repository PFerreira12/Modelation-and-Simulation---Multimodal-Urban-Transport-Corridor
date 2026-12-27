"""Reweight passengers and check administrative censoring with extended runs."""

from itertools import product
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import yaml

from analysis.equity import interval, trips
from analysis.factorial import PROCESSED
from analysis.guide_audit import audit
from analysis.passengers import CAR_OCCUPANCY
from experiments import run_baseline, run_combinations, run_drain, run_high_demand, run_volume


def weighted(frame, cars, factor):
    people = np.where(frame["mode"] == "car", cars, np.minimum(85, factor * frame.weight))
    return np.average(frame.duration, weights=people)


def sensitivity():
    for batch, scale in [("combinations", .4), ("high_demand", .5)]:
        data = pd.read_csv(PROCESSED / batch / "runs.csv")
        for r in data[data.car_scale == scale].itertuples():
            if scale == .4:
                module, setup = run_combinations, r.label
            else:
                module = run_volume if run_high_demand.reused(r.label, r.seed) else run_high_demand
                setup = dict(fixed="S0", bus_priority="S1", conditional="S2")[r.policy]
            folder = module.DEFAULT_OUT / "boavista" / r.label / f"{r.policy}_peak_{r.seed}"
            frame = trips(folder)
            for cars, factor in product([1., CAR_OCCUPANCY, 2.], [.5, 1., 1.5]):
                seconds = weighted(frame, cars, factor)
                if cars == CAR_OCCUPANCY and factor == 1 and abs(seconds-r.all_person_time_s) > 1e-5:
                    raise ValueError(f"Original estimate changed in {folder}")
                yield dict(car_scale=scale, seed=r.seed, setup=setup, cars=cars,
                           factor=factor, seconds=seconds)


def verify_drain(folder):
    config = yaml.safe_load((folder / "config_resolved.yaml").read_text())
    routes, = [f for f in config["run"]["files"] if f.endswith(".rou.xml")]
    flows = ET.parse(routes).findall("flow")
    if not flows or max(float(f.get("end")) for f in flows) != 4500:
        raise ValueError(f"Unexpected demand horizon in {routes}")
    vehicles = ET.parse(folder / "statistics.xml").find("vehicles")
    finished = ET.parse(folder / "tripinfo.xml").findall("tripinfo")
    if (int(vehicles.get("running")) or int(vehicles.get("waiting"))
            or len(finished) != int(vehicles.get("inserted"))
            or any(float(e.get("depart")) - float(e.get("departDelay")) >= 4500 for e in finished)):
        raise ValueError(f"Demand or clearance mismatch in {folder}")
    return dict(last_arrival=max(float(e.get("arrival")) for e in finished),
                late_entries=sum(float(e.get("depart")) >= 4500 for e in finished))


def drainage():
    data = audit([(run_drain, run_drain.drain_command)])
    for r in data.itertuples():
        scale = run_drain.SCALES[r.label]
        root = (run_baseline.DEFAULT_OUT / "boavista/default" if scale == .4
                else run_volume.DEFAULT_OUT / "boavista/cars50")
        name = f"{r.policy}_peak_{r.seed}"
        folder = run_drain.DEFAULT_OUT / "boavista" / r.label / name
        stats = verify_drain(folder)
        short, full = trips(root / name), trips(folder)
        if not full.loc[short.index].equals(short):
            raise ValueError(f"Original trips changed in {folder}")
        setup = dict(fixed="S0", bus_priority="S1", conditional="S2")[r.policy]
        inclusive = trips(folder, include_late=True) if stats["late_entries"] else full
        if len(inclusive) - len(full) != stats["late_entries"]:
            raise ValueError(f"Late entries do not reconcile in {folder}")
        for window, frame in [("cutoff", short), ("drain", full), ("inclusive", inclusive)]:
            yield dict(car_scale=scale, seed=r.seed, setup=setup, window=window,
                       seconds=weighted(frame, CAR_OCCUPANCY, 1), count=len(frame),
                       teleports=r.teleports, **stats)


def paired(data, keys, n):
    for group, block in data.groupby(keys):
        wide = block.pivot(index="seed", columns="setup", values="seconds")
        if len(wide) != n or wide.isna().any().any():
            raise ValueError("Incomplete pairing")
        pairs = [("S0", k) for k in wide if k != "S0"] + [("S2", "S1")]
        for base, alt in pairs:
            yield dict(zip(keys, group), base=base, alternative=alt,
                       **interval(wide[base] - wide[alt]))


def main():
    out = PROCESSED / "robustness"
    out.mkdir(parents=True, exist_ok=True)
    for name, rows, keys, n in [
        ("occupancy", sensitivity(), ["car_scale", "cars", "factor"], 30),
        ("drain", drainage(), ["car_scale", "window"], 10),
    ]:
        frame = pd.DataFrame(rows)
        frame.to_csv(out / f"{name}_runs.csv", index=False, float_format="%.6f")
        pd.DataFrame(paired(frame, keys, n)).to_csv(out / f"{name}.csv", index=False,
                                                    float_format="%.6f")


if __name__ == "__main__":
    main()
