"""Compare peak lockout trials to the paired baseline, including S0."""

import argparse
from pathlib import Path

from analysis.paired import TIMES
from analysis.peak import collect_peak, compare_peak
from experiments.run_baseline import DEFAULT_OUT as BASELINE
from experiments.run_lockout import DEFAULT_OUT, INTERVALS, POLICIES, plan


def collect(baseline, trials):
    return collect_peak(baseline, trials, plan(), "lockout_s", INTERVALS, 90)


def comparisons(runs):
    return compare_peak(runs, "lockout_s", 90, extra_pair=(0, 45))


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
