"""Build the study report and bundle the compact, reproducible results."""

import subprocess
import re
import textwrap
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages

from analysis.factorial import PROCESSED
from analysis.guide_audit import BATCHES

OUT = PROCESSED / "delivery"
DARK, BLUE, GREEN, RED = "#142e48", "#1766ab", "#078373", "#b34039"
APPENDICES = ("passengers/boavista", "warmup/warmup", "lockout/lockout", "delay/delay",
              "extension/extension", "detection/detection", "competition/competition",
              "volume/volume", "high_demand/high_demand")


def read(name):
    return pd.read_csv(PROCESSED / f"{name}.csv")


def page(title, subtitle, note):
    fig = plt.figure(figsize=(11.7, 8.3))
    fig.text(.07, .93, "BOAVISTA     /     PORTO                                      PRIORIDADE SEMAFÓRICA",
             size=10, color=GREEN, weight="bold")
    fig.text(.07, .855, title, size=23, color=DARK, weight="bold")
    fig.text(.07, .809, subtitle, size=11, color=DARK)
    fig.text(.07, .05, note, size=10, color=DARK, linespacing=1.6)
    return fig


def forest(ax, rows, labels, title, adjusted=True):
    y = np.arange(len(rows))
    low, high = ((rows.adjusted_low, rows.adjusted_high) if adjusted else (rows.lower, rows.upper))
    x = rows["mean"]
    ax.axvline(0, color=DARK, lw=1)
    ax.errorbar(x, y, xerr=[x-low, high-x], fmt="o", color=BLUE, capsize=4, lw=2)
    ax.set_yticks(y, labels)
    ax.set_ylim(len(y)-.45, -.55)
    ax.set_title(title, loc="left", color=DARK, size=12, pad=12)
    ax.grid(axis="x", alpha=.2)


def validation():
    fig = page("Quanto tempo se ganha por pessoa?",
               "Procura de 0,40   /   30 sementes novas   /   média de viagens concluídas após o aquecimento",
               "Valores positivos indicam ganhos face a S0. Intervalos de 95% com correção para 18 comparações emparelhadas.\n"
               "Em S2, os sufixos indicam o intervalo mínimo e o limiar de atraso em segundos. A fila usa a via mais carregada por acesso e minuto.")
    data = read("combinations/comparison").query("base == 'S0' and metric == 'all_person_time_s'")
    forest(fig.add_axes([.18,.46,.74,.27]), data, data.alternative, "Poupança face ao plano fixo (s)")
    values = read("combinations/groups")
    table = fig.add_axes([.07,.145,.86,.22])
    table.axis("off")
    cells = [[r.setup, f"{r.all_person_time_s:.2f}", f"{r.side_queue:.3f}", f"{r.hour_priorities:.1f}"]
             for r in values.itertuples()]
    tab = table.table(cellText=cells, colLabels=["Política", "Tempo (s/pessoa)", "Fila lateral (veíc.)", "Ativações/h"],
                      cellLoc="center", bbox=[0,0,1,1])
    for (row, _), cell in tab.get_celld().items():
        cell.set_edgecolor("white")
        cell.set_facecolor(DARK if row == 0 else ("#e5f1f5" if row % 2 else "#f5f9fa"))
        cell.get_text().set_color("white" if row == 0 else DARK)
    return fig


def distribution():
    fig = page("Quem ganha e quem perde?",
               "Mesmas viagens nas sete configurações a 0,40   /   diferenças de duração face a S0",
               "Cada pessoa recebe a variação do seu veículo. A cinzento, tempos iguais. À direita, médias por veículo nas origens extremas.\n"
               "As barras representam médias de 30 sementes. A seleção das origens é exploratória e não identifica o local da perda.")
    data = read("equity/trips").query("setup != 'S0' and mode == 'all'").groupby("setup")[["faster", "slower", "tied"]].mean()
    ax = fig.add_axes([.16,.22,.33,.49])
    ax.set_title("Pessoas por resultado (%)", loc="left", pad=18)
    left = 0
    for col, color, label in [("faster", GREEN, "Ganham"), ("tied", "#b8c5cc", "Igual"),
                              ("slower", RED, "Perdem")]:
        ax.barh(data.index, data[col], left=left, color=color, label=label)
        left = left + data[col]
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(.5, -.07), fontsize=9, frameon=False)
    groups = read("equity/groups").query("mode == 'car' and setup == 'S1' and n == 30").sort_values("mean")
    subset = pd.concat([groups.head(4), groups.tail(4)])
    ax = fig.add_axes([.69,.22,.25,.49])
    ax.set_title("S1 por origem auto (s)", loc="left", pad=18)
    ax.barh(subset.group, subset["mean"], color=np.where(subset["mean"] > 0, GREEN, RED))
    ax.axvline(0, color=DARK, lw=.8)
    ax.grid(axis="x", alpha=.2)
    return fig


def checks():
    fig = page("Filas e fim da observação",
               "Em cima, retirar a condição de fila de S2. Em baixo, prolongar a observação das viagens já iniciadas.",
               "Em cima, 30 sementes e correção para quatro comparações. O valor positivo favorece a remoção da condição.\n"
               "Em baixo, 10 sementes por escala e intervalos individuais de 95%. Um valor positivo favorece S1. Os fluxos terminam aos 4500 s.")
    q = read("queues/comparison")
    q = q[(q.metric == "all_person_time_s") & q.adjusted_low.notna()]
    labels = [f"{r.car_scale:.2f}  ·  " + ("com atraso" if r.base == "A" else "sem atraso")
              for r in q.itertuples()]
    forest(fig.add_axes([.26,.53,.65,.19]), q, labels, "Poupança por pessoa ao retirar a condição (s)")
    d = read("robustness/drain").query("base == 'S2' and window != 'inclusive'")
    labels = [f"{r.car_scale:.2f}  ·  " + ("corte" if r.window == "cutoff" else "até ao fim")
              for r in d.itertuples()]
    forest(fig.add_axes([.26,.19,.65,.19]), d, labels, "Vantagem de S1 sobre S2 por pessoa (s)", False)
    return fig


def report_pages(pdf):
    """Render the study text and tables from the same source as the repository."""
    source = Path("docs/relatorio.md").read_text(encoding="utf-8")
    source = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", source)
    source = source.replace("**", "").replace("`", "")
    source = source.split("## Reprodução")[0]
    sections = re.split(r"(?m)^## ", source)
    for number, section in enumerate(sections, 1):
        title, body = section.strip().split("\n", 1)
        fig = plt.figure(figsize=(11.7, 8.3))
        fig.text(.07, .93, "BOAVISTA     /     MODELAÇÃO E SIMULAÇÃO     /     FEUP",
                 color=GREEN, size=10, weight="bold")
        fig.text(.07, .85, title.lstrip("# "), size=21, color=DARK, weight="bold")
        fig.text(.93, .93, f"{number:02d}", ha="right", color=GREEN, weight="bold")
        y = .79
        for block in body.strip().split("\n\n"):
            if block.startswith("|"):
                rows = [[c.strip() for c in line.strip("|").split("|")] for line in block.splitlines()]
                rows.pop(1)
                height = .044 * len(rows)
                ax = fig.add_axes([.07, y-height+.015, .86, height])
                ax.axis("off")
                widths = np.array([max(12, max(map(len, col))) for col in zip(*rows)])
                table = ax.table(cellText=rows, cellLoc="center", colWidths=widths/widths.sum(),
                                 bbox=[0, 0, 1, 1])
                table.auto_set_font_size(False)
                table.set_fontsize(9 if widths.sum() < 115 else 8)
                for (i, _), cell in table.get_celld().items():
                    cell.set_edgecolor("white")
                    cell.set_facecolor(DARK if i == 0 else ("#e5f1f5" if i % 2 else "#f5f9fa"))
                    cell.get_text().set_color("white" if i == 0 else DARK)
                y -= height + .037
            else:
                for line in textwrap.wrap(block, 113, break_on_hyphens=False):
                    fig.text(.07, y, line, size=11, color=DARK)
                    y -= .029
                y -= .019
        if y < .025:
            raise ValueError(f"Text exceeds page for {title} ({y})")
        fig.text(.07, .04, "SUMO 1.28.0    /    Mesa 3.3.1      •      Métodos e reprodução em docs/relatorio.md",
                 color=GREEN, size=9)
        pdf.savefig(fig)
        plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                         "axes.spines.left": False, "text.color": DARK})
    with PdfPages(OUT / "validation.pdf", metadata={"Title": "Prioridade semafórica na Avenida da Boavista"}) as pdf:
        report_pages(pdf)
        for draw in (validation, distribution, checks):
            fig = draw()
            pdf.savefig(fig)
            plt.close(fig)
    dossier = OUT / "boavista.pdf"
    subprocess.run(["pdfunite", OUT / "validation.pdf",
                    *(PROCESSED / (p + ".pdf") for p in APPENDICES), dossier], check=True)
    files = [Path("README.md"), Path("README_EN.md"), Path("requirements.txt"), Path("environment.yml"), dossier,
             *Path("docs").glob("*.md"), *PROCESSED.glob("*/*.csv"),
             *(mod.DEFAULT_OUT / "summary.csv" for mod, _ in BATCHES),
             Path("results/raw/baseline/comparison.csv")]
    archive = OUT / "boavista.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        for file in sorted(files):
            z.write(file)
    with ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("Invalid archive")
        print(f"{archive} ({len(z.namelist())} files)")


if __name__ == "__main__":
    main()
