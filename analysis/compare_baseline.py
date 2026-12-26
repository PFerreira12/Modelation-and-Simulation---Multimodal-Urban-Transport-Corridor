"""Reproduce the paired S0 comparisons in section 10 of docs/ODD.md."""

import argparse
from pathlib import Path

import pandas as pd

from experiments.run_baseline import DEFAULT_OUT, LEVELS, NO_DELAY, validate
from src.simulation.summarise import SUMMARY_FILE

# Two-sided 95% Student interval for the ten paired seeds checked by validate().
T_975_DF9 = 2.262157162854099


def compare(frame: pd.DataFrame, *, passenger_times: bool = False) -> pd.DataFrame:
    validate(frame.to_dict("records"))
    if frame.sumo_version.nunique(dropna=False) != 1:
        raise ValueError("Mixed SUMO versions")
    metrics = {"bus": "bus_time_loss_s", "car": "car_time_loss_s"}
    if passenger_times:
        metrics = {mode: f"{mode}_person_time_s" for mode in ("all", "bus", "car")}
    if frame[list(metrics.values())].isna().any().any():
        raise ValueError("Missing travel metric")
    results = []
    for demand in LEVELS:
        runs = frame[frame.demand == demand].set_index("seed").sort_index()
        fixed = runs[runs.policy == "fixed"]
        for (label, policy), group in runs.groupby(["label", "policy"]):
            result = {
                "demand": demand, "label": label, "policy": policy,
                "seeds": len(group), "mean_priorities": group.priorities.mean(),
                "teleports": group.teleports.sum(),
                "seeds_with_teleports": (group.teleports > 0).sum(),
            }
            for vehicle, metric in metrics.items():
                # Pandas aligns the two series by seed, independent of file order.
                saving = fixed[metric] - group[metric]
                half_width = T_975_DF9 * saving.sem()
                result.update({
                    metric: group[metric].mean(),
                    f"{vehicle}_saved_s": saving.mean(),
                    f"{vehicle}_ci95_low_s": saving.mean() - half_width,
                    f"{vehicle}_ci95_high_s": saving.mean() + half_width,
                })
            results.append(result)
    return pd.DataFrame(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=DEFAULT_OUT)
    folder = parser.parse_args().folder
    table = compare(pd.read_csv(folder / SUMMARY_FILE))
    table.to_csv(folder / "comparison.csv", index=False, float_format="%.6f")
    print(table.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
