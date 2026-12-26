"""Analyse the detection horizon at peak demand for the paired S1 and S2 trials."""

import argparse
from pathlib import Path

import pandas as pd

from analysis.peak import collect_peak, compare_peak
from experiments.run_baseline import DEFAULT_OUT as BASELINE
from experiments.run_detection import DEFAULT_OUT, LIMITS, POLICIES, plan

SETTING = "detection_eta_s"


def decisions(path, horizon, priorities):
    """Count bus/group pairs once, even when a refusal precedes a grant."""
    log = pd.read_csv(path / "policy_log.csv")
    events = log[log.event.isin(["granted", "clipped", "denied"])]
    # Saved ETAs are rounded to milliseconds and may equal the strict cutoff.
    if not events.eta_s.between(0, horizon).all():
        raise ValueError(f"ETA outside the detection horizon in {path}")
    active = events[events.event != "denied"]
    if len(active) != priorities:
        raise ValueError(f"Activation count mismatch in {path}")
    pairs = ["bus_id", "group_id"]
    passages = len(events.drop_duplicates(pairs))
    served = len(active.drop_duplicates(pairs))
    return dict(logged_passages=passages, served_passages=served,
                refused_only=passages - served,
                extensions=(active.request_kind == "extend_green").sum(),
                early_greens=(active.request_kind == "early_green").sum(),
                mean_activation_eta_s=active.eta_s.mean() if priorities else None)


def comparisons(runs):
    table = compare_peak(runs, SETTING, 20, extra_pair=(10, 15))
    fields = ["logged_passages", "served_passages", "refused_only", "extensions",
              "early_greens", "mean_activation_eta_s"]
    counts = runs.groupby(["policy", SETTING])[fields].mean()
    return table.join(counts, on=["policy", SETTING])


def figure(table, out):
    from analysis.plots import INK, plt

    fig, axes = plt.subplots(1, 3, figsize=(14, 6))
    fig.subplots_adjust(left=.065, right=.965, top=.7, bottom=.25, wspace=.28)
    fig.text(.045, .92, "BOAVISTA    /    PROCURA ELEVADA", color="#006e75", weight="bold")
    fig.text(.045, .83, "Antecedência de deteção dos autocarros", fontsize=20, weight="bold", color=INK)
    for i, (policy, color, label) in enumerate(zip(
        POLICIES, ["#006e75", "#b94b16"], ["S1 · Incondicional", "S2 · Condicional"]
    )):
        rows = table[table.policy == policy].sort_values(SETTING)
        for ax, reference in zip(axes[:2], ["fixed", policy]):
            data = rows[(rows.reference == reference) & (rows.reference_s == 20)]
            mean = data.saved_all_person_time_s
            err = [mean - data.lower_all_person_time_s, data.upper_all_person_time_s - mean]
            ax.errorbar(data[SETTING] + (2*i - 1)*.4, mean, yerr=err, fmt="os"[i],
                        color=color, capsize=4, label=label, ms=7)
        data = rows[rows.reference == "fixed"]
        bars = axes[2].bar(data[SETTING] + (2*i - 1), data.priorities, 1.9, color=color)
        axes[2].bar_label(bars, fmt="%.1f", padding=4, color=INK, fontsize=8)
    axes[2].set_ylim(0, table.priorities.max() * 1.18)
    titles = ["Segundos por pessoa face a S0", "Segundos por pessoa face a 20 s",
              "Prioridades por simulação"]
    for ax, title in zip(axes, titles):
        ax.set_title(title, loc="left", color=INK, pad=15, weight="bold")
        ax.set_xticks([10, 15, 20, 30])
        ax.set_xlim(7, 33)
        ax.set_xlabel("Antecedência de deteção (s)", labelpad=10)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=.3)
        ax.axhline(0, color=INK, lw=.9)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left",
               bbox_to_anchor=(.036, .817), ncol=2, frameon=False)
    fig.text(.045, .10, "Valores positivos indicam tempo poupado. IC de 95% para 10 sementes emparelhadas. Ao centro, cada política é comparada consigo própria.", color=INK)
    fig.text(.045, .055, "Viagens concluídas com entrada a partir dos 900 s. À direita, média de prioridades concedidas durante os 4500 s da simulação.", color=INK)
    fig.savefig(out / "detection.pdf")
    fig.savefig(out / "detection.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--trials", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=Path("results/processed/detection"))
    args = parser.parse_args()
    runs = collect_peak(args.baseline, args.trials, plan(), SETTING, LIMITS, 20,
                        decisions, section="detection")
    table = comparisons(runs)
    args.out.mkdir(parents=True, exist_ok=True)
    runs.to_csv(args.out / "runs.csv", index=False)
    table.to_csv(args.out / "comparison.csv", index=False, float_format="%.6f")
    figure(table, args.out)


if __name__ == "__main__":
    main()
