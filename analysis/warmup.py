"""Diagnose network filling and test sensitivity to the departure cutoff."""

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.compare_baseline import T_975_DF9
from analysis.passengers import CAR_OCCUPANCY
from experiments.run_baseline import DEFAULT_OUT, NO_DELAY, validate

END = 4500
STEP = 0.5
BLOCK = 450
REFERENCE = 2700
CUTOFFS = (900, 1350, 1800, 2250)
STATE = ("running", "halting", "meanSpeed")
OUTCOMES = ("person_time_s", "bus_loss_s", "car_loss_s")
KEY = ["demand", "scenario", "seed"]


def profile(path: Path) -> pd.DataFrame:
    """Average successive five-cycle blocks, retaining the initial ramp."""
    steps = ET.parse(path).iter("step")
    data = np.array([[float(s.attrib[k]) for k in ("time", *STATE)] for s in steps])
    if not len(data) or not np.array_equal(data[:, 0], np.arange(0, END, STEP)):
        raise ValueError(f"Incomplete time series in {path}")
    values = data[:, 1:]
    # SUMO reports -1 for speed on an empty network.
    values[values[:, 0] == 0, 2] = np.nan
    means = np.nanmean(values.reshape(-1, int(BLOCK / STEP), len(STATE)), axis=1)
    if not np.isfinite(means).all() or (means < 0).any():
        raise ValueError(f"Invalid network statistics in {path}")
    return pd.DataFrame(means, columns=STATE).assign(start_s=np.arange(0, END, BLOCK))


def outcomes(folder: Path) -> pd.DataFrame:
    loads = pd.read_csv(folder / "bus_trips.csv", index_col="bus_id").load_pax.to_dict()
    trips = []
    for t in ET.parse(folder / "tripinfo.xml").iter("tripinfo"):
        a = t.attrib
        bus = a["vType"] == "bus"
        weight = loads[a["id"]] if bus else CAR_OCCUPANCY
        trips.append((float(a["depart"]), bus, weight, float(a["duration"]), float(a["timeLoss"])))
    data = pd.DataFrame(trips, columns=["depart", "bus", "weight", "duration", "loss"])
    if not np.isfinite(data.weight).all() or (data.weight < 0).any():
        raise ValueError(f"Invalid passenger count in {folder}")
    rows = []
    for cutoff in CUTOFFS:
        sample = data[data.depart >= cutoff]
        if sample.bus.nunique() != 2:
            raise ValueError(f"Missing trips in {folder} after {cutoff}")
        rows.append(dict(
            start_s=cutoff, bus_trips=sample.bus.sum(), car_trips=(~sample.bus).sum(),
            person_time_s=np.average(sample.duration, weights=sample.weight),
            bus_loss_s=sample.loc[sample.bus, "loss"].mean(),
            car_loss_s=sample.loc[~sample.bus, "loss"].mean(),
        ))
    return pd.DataFrame(rows)


def diagnostics(blocks: pd.DataFrame) -> pd.DataFrame:
    """Paired differences as percentages of the group reference mean."""
    ref = blocks[blocks.start_s >= REFERENCE].groupby(KEY)[list(STATE)].mean()
    early = blocks[blocks.start_s < REFERENCE].set_index(KEY)
    diff = early[list(STATE)] - ref.reindex(early.index)
    diff["start_s"] = early.start_s
    group = diff.reset_index().groupby(["demand", "scenario", "start_s"])[list(STATE)]
    scale = ref.groupby(["demand", "scenario"]).mean()
    mean = 100 * group.mean() / scale
    margin = 100 * T_975_DF9 * group.sem() / scale
    result = mean.add_suffix("_pct").join(margin.add_suffix("_half95_pct"))
    result["within_5pct"] = (mean.abs() <= 5).all(axis=1)
    result["within_10pct"] = (mean.abs() <= 10).all(axis=1)
    return result.reset_index()


def savings(runs: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (level, start), sample in runs.groupby(["demand", "start_s"]):
        paired = sample.pivot(index="seed", columns="scenario", values=list(OUTCOMES))
        for base, policy in [("S0", "S1"), ("S0", "S2"), ("S0", "S2_off"), ("S2", "S1")]:
            row = dict(demand=level, start_s=start, baseline=base, policy=policy)
            for metric in OUTCOMES:
                delta = paired[metric][base] - paired[metric][policy]
                if len(delta) != 10 or not np.isfinite(delta).all():
                    raise ValueError("Expected ten complete seed pairs")
                row[metric] = delta.mean()
                row[metric + "_half95"] = T_975_DF9 * delta.sem()
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=Path("results/processed/warmup"))
    args = parser.parse_args()
    summary = pd.read_csv(args.folder / "summary.csv")
    validate(summary.to_dict("records"))
    if summary.sumo_version.nunique() != 1:
        raise ValueError("Mixed SUMO versions")
    profiles, runs = [], []
    names = {"fixed": "S0", "bus_priority": "S1", "conditional": "S2"}
    for r in summary.itertuples():
        folder = args.folder / "boavista" / r.label / f"{r.policy}_{r.demand}_{r.seed}"
        scenario = "S2_off" if r.label == NO_DELAY else names[r.policy]
        key = dict(demand=r.demand, scenario=scenario, seed=r.seed)
        profiles.append(profile(folder / "summary.xml").assign(**key))
        sample = outcomes(folder)
        first = sample.iloc[0]
        if (first.bus_trips, first.car_trips) != (r.bus_trips, r.car_trips):
            raise ValueError(f"Trip counts differ in {folder}")
        runs.append(sample.assign(**key))
    blocks = pd.concat(profiles, ignore_index=True)
    windows = pd.concat(runs, ignore_index=True)
    args.out.mkdir(parents=True, exist_ok=True)
    diagnosis = diagnostics(blocks)
    differences = savings(windows)
    for name, table in [("blocks", blocks), ("diagnostics", diagnosis),
                        ("windows", windows), ("savings", differences)]:
        table.to_csv(args.out / f"{name}.csv", index=False, float_format="%.6f")

    from analysis.warmup_plot import figure

    figure(diagnosis, differences, args.out)


if __name__ == "__main__":
    main()
