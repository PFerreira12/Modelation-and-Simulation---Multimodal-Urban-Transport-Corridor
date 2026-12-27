"""Common checks and paired estimates for the final Boavista experiments."""

from pathlib import Path

import pandas as pd
from scipy.stats import t

from analysis.guide_audit import audit
from analysis.high_demand import extra_metrics, summarize_delta
from analysis.passengers import CAR_OCCUPANCY, measure
from analysis.volume import traffic

PROCESSED = Path("results/processed")
METRICS = ("all_person_time_s", "side_queue", "g17_side_queue", "main_queue",
           "hour_priorities", "bus_time_loss_s", "car_time_loss_s", "stop_delay_s",
           "bus_person_time_s", "car_person_time_s")


def collect(module, command):
    data = audit([(module, command)])
    rows = []
    for row in data.to_dict("records"):
        path = module.DEFAULT_OUT / "boavista" / row["label"] / f"{row['policy']}_peak_{row['seed']}"
        counts = extra_metrics(path)
        people = measure(path, CAR_OCCUPANCY)
        if counts["logged_priorities"] != row["priorities"] or any(
            row[k] != people[k] for k in ("bus_trips", "car_trips")
        ):
            raise ValueError(f"Inconsistent outcomes in {path}")
        rows.append(row | counts | people | traffic(path))
    return pd.DataFrame(rows)


def contrasts(groups, pairs, seeds, family):
    """Report base minus alternative, with paired seeds and a complete-case check."""
    rows = []
    for base_key, alt_key in pairs:
        base, alt = groups[base_key], groups[alt_key]
        if any(list(g.index) != list(seeds) for g in (base, alt)):
            raise ValueError("Incomplete or duplicate seeds")
        clean = (base.teleports == 0) & (alt.teleports == 0)
        for key in METRICS:
            delta = base[key] - alt[key]
            stats = summarize_delta(delta, clean)
            if key == "all_person_time_s":
                width = t.ppf(1 - .025 / family, len(delta) - 1) * delta.sem()
                stats.update(adjusted_low=delta.mean()-width, adjusted_high=delta.mean()+width)
            rows.append(dict(base=base_key, alternative=alt_key, metric=key, **stats))
    return pd.DataFrame(rows)


def save(name, runs, comparison):
    out = PROCESSED / name
    out.mkdir(parents=True, exist_ok=True)
    by = runs.groupby(["car_scale", "setup"])
    groups = by[list(METRICS)].mean().join(by.agg(
        n=("seed", "size"), teleports=("teleports", "sum"),
        affected=("teleports", lambda s: (s > 0).sum()),
        collisions=("collisions", "sum"), emergency_braking=("emergency_braking", "sum"),
    )).reset_index()
    for key, frame in [("runs", runs), ("groups", groups), ("comparison", comparison)]:
        frame.to_csv(out / f"{key}.csv", index=False, float_format="%.6f")
    return out, groups
