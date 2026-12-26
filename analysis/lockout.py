"""Compare peak lockout trials to the paired baseline, including S0."""

import argparse
from pathlib import Path

import pandas as pd
import yaml

from analysis.compare_baseline import T_975_DF9
from analysis.passengers import CAR_OCCUPANCY, measure
from experiments.run_baseline import DEFAULT_OUT as BASELINE, validate
from experiments.run_lockout import DEFAULT_OUT, INTERVALS, POLICIES, plan
from src.simulation.summarise import summarise_run

TIMES = ("all_person_time_s", "bus_time_loss_s", "car_time_loss_s")


def collect(baseline, trials):
    rows = []
    references = {}
    controls = [("default", p, "peak", s) for s in range(1, 11) for p in ("fixed", *POLICIES)]
    for label, policy, demand, seed in [*controls, *plan()]:
        root = baseline if label == "default" else trials
        path = root / "boavista" / label / f"{policy}_{demand}_{seed}"
        cfg = yaml.safe_load((path / "config_resolved.yaml").read_text())
        interval = cfg["safety"].pop("lockout_s")
        if interval != INTERVALS.get(label, 90) or cfg["network"]["warm_up_s"] != 900:
            raise ValueError(f"Incorrect interval or warm-up in {path}")
        if cfg["run"].pop("policy") != policy or cfg != references.setdefault(seed, cfg):
            raise ValueError(f"Unpaired configuration or input files in {path}")
        row = summarise_run(path)
        if (row["label"], row["policy"], row["demand"], row["seed"]) != (label, policy, demand, seed):
            raise ValueError(f"Unexpected metadata in {path}")
        stats = measure(path, CAR_OCCUPANCY)
        if any(stats[k] != row[k] for k in ("bus_trips", "car_trips")):
            raise ValueError(f"Inconsistent trip counts in {path}")
        rows.append({**row, **stats, "lockout_s": int(interval)})
    validate(rows, set(controls).union(plan()))
    return pd.DataFrame(rows)


def comparisons(runs):
    groups = {(p, t): g.set_index("seed").sort_index()
              for (p, t), g in runs.groupby(["policy", "lockout_s"])}
    results = []
    for (policy, interval), group in groups.items():
        if policy == "fixed":
            continue
        refs = [("fixed", 90), (policy, 90)]
        if interval == 0:
            refs.append((policy, 45))
        if policy == "bus_priority":
            refs.append(("conditional", interval))
        for ref, seconds in refs:
            base = groups[ref, seconds]
            if any(list(g.index) != list(range(1, 11)) for g in (base, group)):
                raise ValueError("Expected 10 matched seeds")
            row = dict(policy=policy, lockout_s=interval, reference=ref, reference_s=seconds,
                       priorities=group.priorities.mean(), teleports=group.teleports.sum())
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
            results.append(row)
    return pd.DataFrame(results)


def figure(table, out):
    from analysis.plots import INK, plt

    fig, axes = plt.subplots(1, 3, figsize=(14, 6))
    fig.subplots_adjust(left=.065, right=.965, top=.7, bottom=.25, wspace=.28)
    fig.text(.045, .92, "BOAVISTA    /    PROCURA ELEVADA", color="#006e75", weight="bold")
    fig.text(.045, .83, "Efeito do intervalo mínimo entre prioridades", fontsize=20,
             weight="bold", color=INK)
    for i, (policy, color, label) in enumerate(zip(
        POLICIES, ["#006e75", "#b94b16"], ["S1 · Incondicional", "S2 · Condicional"]
    )):
        rows = table[table.policy == policy].sort_values("lockout_s")
        for ax, reference in zip(axes[:2], ["fixed", policy]):
            data = rows[(rows.reference == reference) & (rows.reference_s == 90)]
            mean = data.saved_all_person_time_s
            error = [mean - data.lower_all_person_time_s, data.upper_all_person_time_s - mean]
            ax.errorbar(data.lockout_s + (i * 2 - 1) * 3, mean, yerr=error, fmt="os"[i],
                        color=color, capsize=4, label=label, ms=7)
        data = rows[rows.reference == "fixed"]
        bars = axes[2].bar(data.lockout_s + (i * 2 - 1) * 9, data.priorities, 16, color=color)
        axes[2].bar_label(bars, fmt="%.0f", padding=4, color=INK, fontsize=9)
    axes[2].set_ylim(0, table.priorities.max() * 1.18)
    titles = ["Segundos por pessoa face a S0", "Segundos por pessoa face a 90 s",
              "Prioridades por simulação"]
    for ax, title in zip(axes, titles):
        ax.set_title(title, loc="left", color=INK, pad=15, weight="bold")
        ax.set_xticks([0, 45, 90, 180])
        ax.set_xlim(-26, 206)
        ax.set_xlabel("Intervalo mínimo (s)", labelpad=10)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=.3)
        ax.axhline(0, color=INK, lw=.9)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left",
               bbox_to_anchor=(.036, .817), ncol=2, frameon=False)
    fig.text(.045, .10, "Valores positivos indicam tempo poupado. Os intervalos de confiança de 95% usam 10 sementes emparelhadas. Ao centro, cada política é comparada consigo própria.", color=INK)
    fig.text(.045, .055, "Viagens concluídas com entrada a partir dos 900 s. As prioridades incluem toda a simulação de 4500 s.", color=INK)
    fig.savefig(out / "lockout.pdf")
    fig.savefig(out / "lockout.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--trials", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=Path("results/processed/lockout"))
    args = parser.parse_args()
    runs = collect(args.baseline, args.trials)
    table = comparisons(runs)
    args.out.mkdir(parents=True, exist_ok=True)
    runs.to_csv(args.out / "runs.csv", index=False)
    figure(table, args.out)
    table.to_csv(args.out / "comparison.csv", index=False, float_format="%.6f")


if __name__ == "__main__":
    main()
