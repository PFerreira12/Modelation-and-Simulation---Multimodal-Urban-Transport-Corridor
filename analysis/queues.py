"""Does testing the opposing queues change S2's results?"""

import pandas as pd

from analysis.factorial import PROCESSED, contrasts, collect, save
from analysis.high_demand import summarize_delta
from experiments import run_queues, run_high_demand, run_volume

NAMES = {(True, True): "A", (False, True): "B", (True, False): "C", (False, False): "D"}


def compare(runs):
    tables = []
    for scale, block in runs.groupby("car_scale"):
        groups = {k: g.set_index("seed").sort_index() for k, g in block.groupby("setup")}
        pairs = [("A", "B"), ("C", "D"), ("A", "C"), ("B", "D")]
        pairs.extend(("S1", k) for k in "ABCD")
        pairs.extend(("S0", k) for k in "ABCD")
        table = contrasts(groups, pairs, run_queues.SEEDS, family=4)
        primary = (table.base + table.alternative).isin(["AB", "CD"])
        table.loc[~primary, ["adjusted_low", "adjusted_high"]] = float("nan")
        # Difference of paired queue effects with versus without initial delay.
        clean = pd.concat([groups[k].teleports for k in "ABCD"], axis=1).eq(0).all(axis=1)
        interactions = []
        for metric in table.metric.unique():
            a, b, c, d = (groups[k][metric] for k in "ABCD")
            delta = (a - b) - (c - d)
            interactions.append(dict(metric=metric, **summarize_delta(delta, clean)))
        tables.append(table.assign(car_scale=scale))
        tables.append(pd.DataFrame(interactions).assign(
            base="A-B", alternative="C-D", car_scale=scale))
    return pd.concat(tables, ignore_index=True)


def intervention_counts(runs):
    """Report where S2 actually intervened, including non-G17 groups."""
    result = []
    for row in runs.itertuples():
        if row.setup in ("S0", "S1"):
            continue
        if row.setup == "A":
            module = run_volume if run_high_demand.reused(row.label, row.seed) else run_high_demand
        else:
            module = run_queues
        folder = module.DEFAULT_OUT / "boavista" / row.label / f"conditional_peak_{row.seed}"
        log = pd.read_csv(folder / "policy_log.csv")
        active = log[(log.time_s >= 900) & log.event.isin(["granted", "clipped"])]
        counts = active.groupby("group_id").size()
        if counts.sum() != row.hour_priorities:
            raise ValueError(f"Inconsistent priority count in {folder}")
        for i in range(10, 23):
            result.append(dict(car_scale=row.car_scale, seed=row.seed, setup=row.setup,
                               group_id=f"G{i}", priorities=counts.get(f"G{i}", 0)))
    return pd.DataFrame(result)


def main():
    new = collect(run_queues, run_queues.queue_command)
    new["car_scale"] = new.label.map({k: v[0] for k, v in run_queues.SETUPS.items()})
    new["setup"] = new.label.map({k: NAMES[v[1:]] for k, v in run_queues.SETUPS.items()})
    old = pd.read_csv(PROCESSED / "high_demand/runs.csv")
    old = old[old.car_scale.isin([.45, .5])].copy()
    old["setup"] = old.policy.map(dict(fixed="S0", bus_priority="S1", conditional="A"))
    runs = pd.concat([old, new], join="inner", ignore_index=True)
    if not runs.signals_safe.all() or runs.sumo_version.nunique() != 1:
        raise ValueError("Unsafe signals or mixed versions")
    counts = intervention_counts(runs)
    out, _ = save("queues", runs, compare(runs))
    counts.to_csv(out / "intersections.csv", index=False)


if __name__ == "__main__":
    main()
