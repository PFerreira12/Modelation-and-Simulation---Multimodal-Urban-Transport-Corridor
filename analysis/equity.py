"""Distribution of travel-time changes on common completed journeys."""

import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
from scipy.stats import t

from analysis.factorial import PROCESSED
from analysis.passengers import CAR_OCCUPANCY
from experiments.run_combinations import DEFAULT_OUT, SEEDS, SETUPS


def trips(path, *, include_late=False):
    buses = pd.read_csv(path / "bus_trips.csv", index_col="bus_id", dtype={"line_id": str})
    if not buses.index.is_unique:
        raise ValueError(f"Duplicate buses in {path}")
    rows = []
    for element in ET.parse(path / "tripinfo.xml").iter("tripinfo"):
        a = element.attrib
        start = float(a["depart"])
        if start < 900 or (start >= 4500 and not include_late):
            continue
        key = a["id"]
        duration = float(a["duration"])
        if a["vType"] == "car":
            mode, group, weight = "car", key.split("_to_")[0], CAR_OCCUPANCY
        else:
            bus = buses.loc[key]
            if bus.travel_time_s != duration or bus.entry_time_s != start:
                raise ValueError(f"Inconsistent bus times for {key}")
            mode, group, weight = "bus", bus.line_id, bus.load_pax
        rows.append((key, mode, group, weight, duration, float(a["timeLoss"]),
                     start - float(a["departDelay"])))
    return pd.DataFrame(rows, columns=["id", "mode", "group", "weight", "duration",
                                      "loss", "scheduled"]).set_index("id", verify_integrity=True)


def matched(samples):
    ids = samples["S0"].index
    for frame in samples.values():
        ids = ids.intersection(frame.index)
    common = {k: v.loc[ids] for k, v in samples.items()}
    keys = ["scheduled", "mode", "group", "weight"]
    if not len(ids) or any(not v[keys].equals(common["S0"][keys]) for v in common.values()):
        raise ValueError("Incompatible trips")
    return common


def changes(delta, weights):
    if weights.sum() <= 0:
        raise ValueError("No passengers")
    return dict(seconds=np.average(delta, weights=weights),
                faster=100*np.average(delta > 0, weights=weights),
                slower=100*np.average(delta < 0, weights=weights),
                tied=100*np.average(delta == 0, weights=weights))


def interval(g):
    margin = t.ppf(.975, len(g)-1)*g.sem() if len(g) > 1 else np.nan
    return dict(n=len(g), mean=g.mean(), lower=g.mean()-margin, upper=g.mean()+margin)


def main():
    outcomes, groups, tails = [], [], []
    for seed in SEEDS:
        folders = {k: DEFAULT_OUT / "boavista" / k / f"{v[0]}_peak_{seed}"
                   for k, v in SETUPS.items()}
        samples = {k: trips(path) for k, path in folders.items()}
        common = matched(samples)
        for label, frame in common.items():
            keys = dict(seed=seed, setup=label)
            delta = common["S0"].duration - frame.duration
            stops = pd.read_csv(folders[label] / "bus_stops.csv")
            delays = stops.loc[stops.arrival_s >= 900, "schedule_delay_s"]
            tails.append(dict(**keys, metric="stop_delay", p90=delays.quantile(.9),
                              p95=delays.quantile(.95), count=len(delays)))
            for mode in ("car", "bus", "all"):
                subset = frame if mode == "all" else frame[frame["mode"] == mode]
                total = len(samples[label]) if mode == "all" else (samples[label]["mode"] == mode).sum()
                outcomes.append(dict(**keys, mode=mode, matched=len(subset), completed=total,
                                     **changes(delta.loc[subset.index], subset.weight)))
                if mode != "all":
                    tails.append(dict(**keys, metric=mode+"_loss", p90=subset.loss.quantile(.9),
                                      p95=subset.loss.quantile(.95), count=len(subset)))
            for (mode, group), part in frame.groupby(["mode", "group"]):
                groups.append(dict(**keys, mode=mode, group=group, vehicles=len(part),
                                   seconds=delta.loc[part.index].mean()))
    out = PROCESSED / "equity"
    out.mkdir(parents=True, exist_ok=True)
    by_group = pd.DataFrame(groups)
    summary = [dict(setup=k, mode=m, group=g, vehicles=v.vehicles.sum(), **interval(v.seconds))
               for (k, m, g), v in by_group.groupby(["setup", "mode", "group"])]
    for name, data in [("trips", outcomes), ("percentiles", tails), ("group_runs", groups),
                       ("groups", summary)]:
        pd.DataFrame(data).to_csv(out / f"{name}.csv", index=False, float_format="%.6f")


if __name__ == "__main__":
    main()
