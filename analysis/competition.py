"""Compare competing bus requests and passenger outcomes for S2 at peak."""

import argparse
from pathlib import Path

import pandas as pd

from analysis.paired import paired_stats
from analysis.peak import collect_peak
from experiments.run_baseline import DEFAULT_OUT as BASELINE
from experiments.run_competition import DEFAULT_OUT, RULES, plan

REFERENCE = "delay_only"
NAMES = {REFERENCE: "Atraso", "delay_x_load": "Atraso × passageiros",
         "first_come": "Chegada prevista", "off": "Sem competição"}


def contested(path, rule, priorities):
    log = pd.read_csv(path / "policy_log.csv")
    active = log[log.event.isin(["granted", "clipped"])]
    if len(active) != priorities:
        raise ValueError(f"Priority count mismatch in {path}")
    # With competition disabled the log contains no rival information.
    return {"priorities_with_rival": None if rule == "off" else active.rival_id.notna().sum()}


def comparisons(runs):
    controls = {p: runs[runs.policy == p].set_index("seed").sort_index()
                for p in ("fixed", "bus_priority")}
    groups = {rule: g.set_index("seed").sort_index()
              for rule, g in runs[runs.policy == "conditional"].groupby("competition")}
    rows = []
    for rule in NAMES:
        group = groups[rule]
        for name, base in {**controls, REFERENCE: groups[REFERENCE]}.items():
            rows.append(dict(rule=rule, reference=name, priorities=group.priorities.mean(),
                             teleports=group.teleports.sum(),
                             priorities_with_rival=group.priorities_with_rival.mean(),
                             **paired_stats(base, group)))
    return pd.DataFrame(rows)


def figure(table, out):
    from analysis.plots import INK, plt

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5), sharey=True)
    fig.subplots_adjust(left=.195, right=.95, top=.7, bottom=.26, wspace=.23)
    fig.text(.045, .92, "BOAVISTA    /    PROCURA ELEVADA", color="#006e75", weight="bold")
    fig.text(.045, .82, "S2 · Escolha entre autocarros com pedidos incompatíveis",
             fontsize=18, weight="bold", color=INK)
    for ax, ref, title in zip(axes, ["fixed", REFERENCE],
                              ["Poupança face ao plano fixo", "Ganho face à regra de maior atraso"]):
        data = table[table.reference == ref].set_index("rule")
        for i, rule in enumerate(NAMES):
            row = data.loc[rule]
            mean = row.saved_all_person_time_s
            color = "#006e75" if rule == REFERENCE else "#b94b16"
            ax.errorbar(mean, i, xerr=[[mean - row.lower_all_person_time_s],
                                       [row.upper_all_person_time_s - mean]],
                        fmt="o", color=color, capsize=4, ms=7)
            ax.annotate(f"{mean:.2f}".replace(".", ","), (1.01, i),
                        xycoords=("axes fraction", "data"), va="center", color=color)
        ax.set_title(title, loc="left", color=INK, weight="bold", pad=12)
        ax.set_yticks(range(4), list(NAMES.values()))
        ax.set_ylim(3.5, -.5)
        ax.set_xlabel("Segundos por pessoa", labelpad=10)
        ax.grid(axis="x", alpha=.3)
        ax.axvline(0, color=INK, lw=.9)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=7, colors=INK)
    fig.text(.045, .095, "Valores positivos indicam tempo poupado. Intervalos de confiança de 95% para 10 sementes emparelhadas.", color=INK)
    fig.text(.045, .05, "Viagens concluídas com entrada a partir dos 900 s. A ocupação dos autocarros é simulada.", color=INK)
    fig.savefig(out / "competition.pdf")
    fig.savefig(out / "competition.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--trials", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=Path("results/processed/competition"))
    args = parser.parse_args()
    runs = collect_peak(args.baseline, args.trials, plan(), "competition",
                        {r: r for r in RULES}, REFERENCE, contested, section="conditional")
    table = comparisons(runs)
    args.out.mkdir(parents=True, exist_ok=True)
    runs.to_csv(args.out / "runs.csv", index=False)
    table.to_csv(args.out / "comparison.csv", index=False, float_format="%.6f")
    figure(table, args.out)


if __name__ == "__main__":
    main()
