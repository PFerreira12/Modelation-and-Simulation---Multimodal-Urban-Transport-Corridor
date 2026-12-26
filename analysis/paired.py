"""Paired savings for one group of ten trials against a matching control."""

from analysis.compare_baseline import T_975_DF9

TIMES = ("all_person_time_s", "bus_time_loss_s", "car_time_loss_s")


def paired_stats(base, group):
    """Return control minus trial, with both data frames indexed by seed."""
    row = {}
    if any(list(g.index) != list(range(1, 11)) for g in (base, group)):
        raise ValueError("Expected 10 matched seeds")
    clean = (base.teleports == 0) & (group.teleports == 0)
    row["pairs_without_teleports"] = clean.sum()
    for metric in TIMES:
        delta = base[metric] - group[metric]
        if delta.isna().any():
            raise ValueError(f"Missing {metric}")
        row["saved_without_teleports_" + metric] = delta[clean].mean()
        margin = T_975_DF9 * delta.sem()
        row[metric] = group[metric].mean()
        row["saved_" + metric] = delta.mean()
        row["lower_" + metric] = delta.mean() - margin
        row["upper_" + metric] = delta.mean() + margin
        row["median_saved_" + metric] = delta.median()
    return row
