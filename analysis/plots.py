"""Publication figures for the Boavista baseline."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
import pandas as pd

from experiments.run_baseline import LEVELS, NO_DELAY

INK = "#162d49"
SERIES = [
    ("default", "bus_priority", "S1 · Prioridade incondicional", "#006e75", "o"),
    ("default", "conditional", "S2 · Prioridade condicional", "#b94b16", "s"),
    (NO_DELAY, "conditional", "S2 · Sem atraso inicial", "#7352a3", "D"),
]


def panel(ax, data, metric, title):
    ax.set_title(title, loc="left", fontsize=13, weight="bold", color=INK, pad=15)
    ax.set_yticks([8, 4, 0], ["Baixa", "Normal", "Elevada"])
    ax.set_ylim(-2, 10)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#dde4ea", lw=.8)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=7, colors=INK)
    for y in (2, 6):
        ax.axhline(y, color="#e1e7ec", lw=.8)
    ax.axvline(0, color="#738599", lw=1)
    for i, (label, policy, name, color, marker) in enumerate(SERIES):
        group = data[(data.label == label) & (data.policy == policy)].set_index("demand").loc[list(LEVELS)]
        y = np.array([9, 5, 1]) - i
        if metric:
            x = group[f"{metric}_saved_s"]
            error = [x - group[f"{metric}_ci95_low_s"], group[f"{metric}_ci95_high_s"] - x]
            ax.errorbar(x, y, xerr=error, fmt=marker, ms=6, color=color, capsize=3,
                        lw=1.6, label=name)
        else:
            x = group.mean_priorities
            ax.hlines(y, 0, x, color=color, lw=2)
            ax.plot(x, y, marker, color=color, ms=6)
        for value, pos in zip(x, y):
            ax.annotate(f"{value:.1f}".replace(".", ","), (1.02, pos),
                        xycoords=("axes fraction", "data"), va="center", color=color,
                        fontsize=10, weight="bold")
    if metric:
        ax.set_xlim(-2, 19)
        ax.set_xticks([0, 5, 10, 15])
        ax.set_xlabel("Segundos poupados", color=INK, labelpad=10)
    else:
        ax.set_xlim(0, 210)
        ax.set_xlabel("Intervenções por simulação", color=INK, labelpad=10)


def figures(people: pd.DataFrame, vehicles: pd.DataFrame, out: Path):
    occupancy = str(people.car_occupancy.iloc[0]).replace(".", ",")
    pages = [
        (people, "passengers", "Tempo de viagem poupado por pessoa",
         [("all", "Todos os modos"), ("bus", "Autocarros"), ("car", "Automóveis")],
         f"Ocupação simulada nos autocarros e {occupancy} pessoas por automóvel (INE, IMob 2017, AMP)."),
        (vehicles, "vehicles", "Redução do tempo perdido por veículo",
         [("bus", "Autocarros"), ("car", "Automóveis"), (None, "Prioridades concedidas")],
         "O tempo perdido é o indicador timeLoss do SUMO. As intervenções são médias das 10 simulações."),
    ]
    with PdfPages(out / "boavista.pdf") as pdf:
        for i, (table, stem, title, panels, note) in enumerate(pages, 1):
            fig, axes = plt.subplots(1, 3, figsize=(14, 7))
            fig.subplots_adjust(left=.085, right=.95, top=.71, bottom=.22, wspace=.66)
            fig.text(.04, .94, f"BOAVISTA    /    SIMULAÇÃO DE TRÁFEGO                                     0{i}   /   02",
                     color="#006e75", weight="bold")
            fig.text(.04, .87, title, size=21, weight="bold", color=INK)
            for ax, (metric, heading) in zip(axes, panels):
                panel(ax, table, metric, heading)
            fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left",
                       bbox_to_anchor=(.033, .847), ncol=3, frameon=False, labelcolor=INK)
            fig.text(.04, .095, "Poupança face a S0 (plano fixo) por nível de procura. As barras indicam IC de 95% para diferenças emparelhadas entre 10 sementes.", color=INK)
            fig.text(.04, .055, note + " Só viagens concluídas com entrada a partir dos 900 s.", color=INK)
            pdf.savefig(fig)
            fig.savefig(out / f"{stem}.png", dpi=200)
            plt.close(fig)
