"""Show policy effects and network loading along the car-demand sweep."""

from matplotlib.backends.backend_pdf import PdfPages

from analysis.plots import INK, plt

STYLES = {
    "fixed": ("S0 · Plano fixo", "#655599", "D"),
    "bus_priority": ("S1 · Incondicional", "#006e75", "o"),
    "conditional": ("S2 · Condicional", "#b94b16", "s"),
}


def panels(title, headings, scales):
    fig, axes = plt.subplots(1, 2, figsize=(13, 6))
    fig.subplots_adjust(left=.075, right=.965, top=.7, bottom=.24, wspace=.21)
    fig.text(.045, .92, "BOAVISTA    /    VOLUME AUTOMÓVEL", color="#006e75", weight="bold")
    fig.text(.045, .835, title, size=19, weight="bold", color=INK)
    for ax, heading in zip(axes, headings):
        ax.set_title(heading, loc="left", color=INK, weight="bold", pad=14)
        ax.set_xticks(scales, [f"{v:.2f}".replace(".", ",") for v in scales])
        ax.set_xlim(.18, .52)
        ax.set_xlabel("Fator de procura automóvel", labelpad=10)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=.35)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6, colors=INK)
    return fig, axes


def save(fig, ax, pdf, path, note):
    fig.legend(*ax.get_legend_handles_labels(), loc="upper left",
               bbox_to_anchor=(.036, .82), ncol=3, frameon=False, labelcolor=INK)
    fig.text(.045, .10, note, color=INK)
    fig.text(.045, .055, "Mesmas condições de hora de ponta para os autocarros em todas as escalas. O fator 0,40 corresponde à referência.", color=INK)
    pdf.savefig(fig)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def figure(table, groups, out):
    scales = sorted(groups.car_scale.unique())
    with PdfPages(out / "volume.pdf") as pdf:
        fig, (left, right) = panels(
            "Tempo de viagem poupado por pessoa",
            ["Segundos poupados face a S0", "Vantagem de S1 sobre S2 em segundos"], scales)
        for ax in (left, right):
            ax.axhline(0, color=INK, lw=1)
        for (reference, policy), rows in table.groupby(["reference", "policy"]):
            label, color, marker = STYLES[policy]
            if reference == "fixed":
                ax = left
                offset = -.003 if policy == "bus_priority" else .003
            else:
                ax, offset, color = right, 0, INK
            y = rows.saved_all_person_time_s
            err = [y - rows.lower_all_person_time_s, rows.upper_all_person_time_s - y]
            ax.errorbar(rows.car_scale + offset, y, yerr=err, fmt=marker, capsize=4,
                        ms=6, color=color, label=label)
        save(fig, left, pdf, out / "savings.png",
             "Diferenças emparelhadas com IC de 95% para 10 sementes. Incluem-se viagens concluídas com entrada a partir dos 900 s.")

        fig, (left, right) = panels(
            "Carga da rede e duração das viagens",
            ["Veículos imobilizados em média", "Tempo de viagem por pessoa (s)"], scales)
        for policy, (label, color, marker) in STYLES.items():
            data = groups[groups.policy == policy]
            left.plot(data.car_scale, data.mean_halting, marker=marker, color=color, label=label)
            right.plot(data.car_scale, data.person_time_s, marker=marker, color=color)
        left.set_ylim(bottom=0)
        save(fig, left, pdf, out / "traffic.png",
             "Médias de 10 sementes. Veículos imobilizados entre 900 e 4500 s. Duração de viagens concluídas com entrada a partir dos 900 s.")
