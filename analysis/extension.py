"""Measure passenger savings and signal interventions at four green extension limits."""

import argparse
from pathlib import Path

import pandas as pd

from analysis.peak import collect_peak, compare_peak
from experiments.run_baseline import DEFAULT_OUT as BASELINE
from experiments.run_extension import DEFAULT_OUT, LIMITS, POLICIES, plan

SETTING = "max_extension_s"


def interventions(path, limit, priorities):
    log = pd.read_csv(path / "policy_log.csv")
    active = log.event.isin(["granted", "clipped"])
    extended = log.loc[active & (log.request_kind == "extend_green"), "extension_s"]
    early = (active & (log.request_kind == "early_green")).sum()
    recovery = log.loc[(log.event == "recovery") & (log.extension_s > 0), "extension_s"]
    if len(extended) + early != priorities:
        raise ValueError(f"Priority count mismatch in {path}")
    if not extended.between(0, limit).all() or (recovery > limit).any():
        raise ValueError(f"Invalid extension in {path}")
    return dict(extensions=len(extended), early_greens=early,
                extended_s=extended.sum(), recovery_extensions=len(recovery),
                recovery_extended_s=recovery.sum())


def comparisons(runs):
    table = compare_peak(runs, SETTING, 10, extra_pair=(20, 15))
    fields = ["extensions", "early_greens", "extended_s", "recovery_extensions",
              "recovery_extended_s"]
    counts = runs.groupby(["policy", SETTING])[fields].mean()
    return table.join(counts, on=["policy", SETTING])


def figure(table, out):
    from analysis.plots import INK, plt

    fig, axes = plt.subplots(1, 3, figsize=(14, 6))
    fig.subplots_adjust(left=.065, right=.965, top=.7, bottom=.25, wspace=.28)
    fig.text(.045, .92, "BOAVISTA    /    PROCURA ELEVADA", color="#006e75", weight="bold")
    fig.text(.045, .83, "Efeito da extensão máxima do verde", fontsize=20, weight="bold", color=INK)
    for i, (policy, color, label) in enumerate(zip(
        POLICIES, ["#006e75", "#b94b16"], ["S1 · Incondicional", "S2 · Condicional"]
    )):
        rows = table[table.policy == policy].sort_values(SETTING)
        for ax, reference in zip(axes[:2], ["fixed", policy]):
            data = rows[(rows.reference == reference) & (rows.reference_s == 10)]
            mean = data.saved_all_person_time_s
            error = [mean - data.lower_all_person_time_s, data.upper_all_person_time_s - mean]
            ax.errorbar(data[SETTING] + (i * 2 - 1) * .35, mean, yerr=error, fmt="os"[i],
                        color=color, capsize=4, label=label, ms=7)
        data = rows[rows.reference == "fixed"]
        bars = axes[2].bar(data[SETTING] + (i * 2 - 1), data.extensions, 1.8, color=color)
        axes[2].bar_label(bars, fmt="%.1f", padding=4, color=INK, fontsize=9)
    axes[2].set_ylim(0, table.extensions.max() * 1.18)
    titles = ["Segundos por pessoa face a S0", "Segundos por pessoa face a 10 s",
              "Extensões por simulação"]
    for ax, title in zip(axes, titles):
        ax.set_title(title, loc="left", color=INK, pad=15, weight="bold")
        ax.set_xticks([5, 10, 15, 20])
        ax.set_xlim(2.5, 22.5)
        ax.set_xlabel("Extensão máxima (s)", labelpad=10)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=.3)
        ax.axhline(0, color=INK, lw=.9)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left",
               bbox_to_anchor=(.036, .817), ncol=2, frameon=False)
    fig.text(.045, .10, "Valores positivos indicam tempo poupado. IC de 95% para 10 sementes emparelhadas. Ao centro, cada política é comparada consigo própria.", color=INK)
    fig.text(.045, .055, "Viagens concluídas com entrada a partir dos 900 s. À direita, extensões concedidas a autocarros nos 4500 s, excluindo recuperações do ciclo.", color=INK)
    fig.savefig(out / "extension.pdf")
    fig.savefig(out / "extension.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--trials", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=Path("results/processed/extension"))
    args = parser.parse_args()
    runs = collect_peak(args.baseline, args.trials, plan(), SETTING, LIMITS, 10, interventions)
    table = comparisons(runs)
    args.out.mkdir(parents=True, exist_ok=True)
    runs.to_csv(args.out / "runs.csv", index=False)
    table.to_csv(args.out / "comparison.csv", index=False, float_format="%.6f")
    figure(table, args.out)


if __name__ == "__main__":
    main()
