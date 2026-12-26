"""Analyse paired S2 peak trials against S0, S1 and the 30 s reference."""

import argparse
from copy import deepcopy
from pathlib import Path

import pandas as pd
import yaml

from analysis.paired import paired_stats
from analysis.passengers import CAR_OCCUPANCY, measure
from experiments.run_baseline import DEFAULT_OUT as BASELINE, NO_DELAY, validate
from experiments.run_delay import DEFAULT_OUT, TRIALS, plan
from src.simulation.summarise import summarise_run


def check_config(cfg, reference, policy, seed, threshold, initial):
    expected = deepcopy(reference)
    expected["run"].update(policy=policy, demand="peak", seed=seed)
    expected["conditional"]["delay_threshold_s"] = threshold
    if not initial:
        for level in expected["demand"].values():
            level["initial_delay_s"] = False
    if (cfg != expected or cfg["safety"]["lockout_s"] != 90
            or cfg["network"]["warm_up_s"] != 900 or not cfg["conditional"]["use_delay"]
            or not reference["demand"]["peak"]["initial_delay_s"]):
        raise ValueError(f"Unmatched configuration for {policy}, seed {seed}, threshold {threshold}")


def collect(baseline, trials):
    controls = [
        (label, policy, "peak", seed)
        for seed in range(1, 11)
        for label, policy in [("default", "fixed"), ("default", "bus_priority"),
                              ("default", "conditional"), (NO_DELAY, "conditional")]
    ]
    rows, references = [], {}
    for label, policy, demand, seed in [*controls, *plan()]:
        root = trials if label in TRIALS else baseline
        path = root / "boavista" / label / f"{policy}_{demand}_{seed}"
        cfg = yaml.safe_load((path / "config_resolved.yaml").read_text())
        threshold, initial = TRIALS.get(label, (30, label != NO_DELAY))
        check_config(cfg, references.setdefault(seed, cfg), policy, seed, threshold, initial)
        row = summarise_run(path)
        if (row["label"], row["policy"], row["demand"], row["seed"]) != (label, policy, demand, seed):
            raise ValueError(f"Unexpected metadata in {path}")
        stats = measure(path, CAR_OCCUPANCY)
        if any(stats[k] != row[k] for k in ("bus_trips", "car_trips")):
            raise ValueError(f"Inconsistent trip counts in {path}")
        rows.append({**row, **stats, "threshold_s": threshold, "initial_delay": initial})
    validate(rows, set(controls).union(plan()))
    return pd.DataFrame(rows)


def comparisons(runs):
    controls = {p: runs[runs.policy == p].set_index("seed").sort_index()
                for p in ("fixed", "bus_priority")}
    groups = {key: g.set_index("seed").sort_index() for key, g in
              runs[runs.policy == "conditional"].groupby(["threshold_s", "initial_delay"])}
    results = []
    for (threshold, initial), group in groups.items():
        refs = {**controls, "S2_30": groups[30, initial]}
        if initial:
            refs["S2_without_initial"] = groups[threshold, False]
        if threshold == 0:
            refs["S2_15"] = groups[15, initial]
        for name, base in refs.items():
            results.append(dict(threshold_s=threshold, initial_delay=initial, reference=name,
                                priorities=group.priorities.mean(), teleports=group.teleports.sum(),
                                **paired_stats(base, group)))
    return pd.DataFrame(results)


def figure(table, out):
    import numpy as np
    from analysis.plots import INK, plt

    fig, axes = plt.subplots(1, 3, figsize=(14, 6))
    fig.subplots_adjust(left=.06, right=.97, top=.69, bottom=.24, wspace=.25)
    fig.text(.045, .92, "BOAVISTA    /    PROCURA ELEVADA", color="#006e75", weight="bold")
    fig.text(.045, .83, "Prioridade condicional em função do atraso do autocarro",
             fontsize=20, weight="bold", color=INK)
    thresholds = sorted(table.threshold_s.unique())
    x = np.arange(len(thresholds))
    for initial, label, color, marker in [
        (True, "Com atraso inicial", "#006e75", "o"),
        (False, "Sem atraso inicial", "#b94b16", "s"),
    ]:
        rows = table[table.initial_delay == initial].sort_values("threshold_s")
        shift = -1 if initial else 1
        for ax, reference in zip(axes, ["fixed", "S2_30"]):
            data = rows[rows.reference == reference]
            mean = data.saved_all_person_time_s
            err = [mean - data.lower_all_person_time_s, data.upper_all_person_time_s - mean]
            ax.errorbar(x + shift * .09, mean, yerr=err, fmt=marker, capsize=4,
                        ms=7, color=color, label=label)
        bars = axes[2].bar(x + shift * .20, rows[rows.reference == "fixed"].priorities,
                           .38, color=color)
        axes[2].bar_label(bars, fmt="%.1f", padding=4, color=INK, fontsize=8)
    axes[2].set_ylim(0, table.priorities.max() * 1.15)
    for ax, title in zip(axes, ["Segundos por pessoa face a S0",
                                "Segundos por pessoa face a S2 a 30 s",
                                "Prioridades por simulação"]):
        ax.set_title(title, loc="left", color=INK, pad=15, weight="bold")
        ax.set_xticks(x, thresholds)
        ax.set_xlabel("Limiar de atraso (s)", labelpad=10)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=.3)
        ax.axhline(0, color=INK, lw=.9)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left",
               bbox_to_anchor=(.036, .81), ncol=2, frameon=False)
    fig.text(.045, .10, "Valores positivos indicam tempo poupado. IC de 95% para 10 sementes emparelhadas. Ao centro, cada série mantém a mesma hipótese de atraso inicial.", color=INK)
    fig.text(.045, .055, "Intervalo mínimo entre prioridades de 90 s. Viagens concluídas com entrada a partir dos 900 s. As prioridades incluem toda a simulação de 4500 s.", color=INK)
    fig.savefig(out / "delay.pdf")
    fig.savefig(out / "delay.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--trials", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=Path("results/processed/delay"))
    args = parser.parse_args()
    runs = collect(args.baseline, args.trials)
    table = comparisons(runs)
    args.out.mkdir(parents=True, exist_ok=True)
    runs.to_csv(args.out / "runs.csv", index=False)
    table.to_csv(args.out / "comparison.csv", index=False, float_format="%.6f")
    figure(table, args.out)


if __name__ == "__main__":
    main()
