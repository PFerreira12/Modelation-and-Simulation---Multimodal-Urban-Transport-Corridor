"""Visual summary of warm-up diagnostics and paired policy differences."""

from pathlib import Path

import numpy as np
import pandas as pd

from analysis.plots import INK, plt
from experiments.run_baseline import LEVELS


def figure(diagnostics: pd.DataFrame, differences: pd.DataFrame, out: Path):
    fig, (left, right) = plt.subplots(1, 2, figsize=(14, 7))
    fig.subplots_adjust(left=.16, right=.96, top=.74, bottom=.22, wspace=.28)
    fig.text(.045, .92, "BOAVISTA    /    AQUECIMENTO", color="#006e75", weight="bold")
    fig.text(.045, .85, "A vantagem de S1 mantém-se ao excluir os primeiros minutos",
             fontsize=19, weight="bold", color=INK)
    d = diagnostics[diagnostics.start_s >= 900].copy()
    d["max_pct"] = d[["running_pct", "halting_pct", "meanSpeed_pct"]].abs().max(axis=1)
    matrix = d.pivot(index=["demand", "scenario"], columns="start_s", values="max_pct")
    labels = dict(zip(LEVELS, ["Baixa", "Normal", "Elevada"]))
    left.set_title("Maior desvio face aos últimos 30 min", loc="left", pad=15, color=INK)
    left.imshow(matrix, aspect="auto", cmap="YlOrBr", vmin=0, vmax=15)
    for (i, j), value in np.ndenumerate(matrix.to_numpy()):
        left.text(j, i, f"{value:.1f}%".replace(".", ","), ha="center", va="center",
                  color="white" if value >= 9 else INK, weight="bold" if value > 10 else "normal")
    left.set_yticks(range(len(matrix)), [
        f"{labels[level]}  ·  {name.replace('S2_off', 'S2 sem atraso')}" for level, name in matrix.index
    ])
    for y in [3.5, 7.5]:
        left.axhline(y, color="white", lw=3)
    left.set_xticks(range(len(matrix.columns)), matrix.columns)
    left.set_xlabel("Início do bloco de 450 s (s)", labelpad=10)
    right.set_title("Segundos poupados por pessoa com S1 face a S2", loc="left", pad=15, color=INK)
    paired = differences[differences.baseline == "S2"]
    for i, (level, color) in enumerate(zip(LEVELS, ["#006e75", "#b94b16", "#7352a3"])):
        group = paired[paired.demand == level]
        right.errorbar(np.arange(len(group)) + .12 * (i - 1), group.person_time_s,
                       yerr=group.person_time_s_half95, fmt="osD"[i], capsize=4,
                       color=color, label=labels[level])
    right.set_xticks(range(len(matrix.columns)), matrix.columns)
    right.set_xlabel("Início da recolha de viagens (s)", labelpad=10)
    right.set_ylim(0, 12)
    right.grid(axis="y", alpha=.3)
    right.legend(ncol=3, loc="upper center", frameon=False)
    for ax in (left, right):
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=7, colors=INK)
    fig.text(.045, .09, "À esquerda, maior desvio absoluto entre veículos em circulação, veículos imobilizados e velocidade média. A negrito, desvios superiores a 10%.", color=INK)
    fig.text(.045, .05, "À direita, diferenças emparelhadas com IC de 95% para 10 sementes. Todas as janelas terminam aos 4500 s. A procura automóvel sobe aos 900 s.", color=INK)
    fig.savefig(out / "warmup.pdf")
    fig.savefig(out / "warmup.png", dpi=180)
    plt.close(fig)
