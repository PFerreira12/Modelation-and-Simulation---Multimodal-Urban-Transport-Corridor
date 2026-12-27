"""Policy differences and congestion diagnostics for the 30-seed study."""

from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.ticker import FuncFormatter

from analysis.plots import INK, plt
from analysis.volume_plot import STYLES


def page(title, scales):
    fig, axes = plt.subplots(1, 2, figsize=(13, 6))
    fig.subplots_adjust(left=.075, right=.97, top=.7, bottom=.24, wspace=.23)
    fig.text(.045, .92, "BOAVISTA    /    PROCURA ELEVADA    /    30 SEMENTES", color="#006e75", weight="bold")
    fig.text(.045, .835, title, size=19, weight="bold", color=INK)
    for ax in axes:
        ax.set_xticks(scales, [f"{v:.3f}".replace(".", ",") for v in scales])
        ax.set_xlim(.414, .511)
        ax.set_xlabel("Fator de procura automóvel", labelpad=10)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=.35)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6, colors=INK)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}".replace(".", ",")))
    return fig, axes


def save(fig, ax, pdf, path, notes):
    fig.legend(*ax.get_legend_handles_labels(), loc="upper left",
               bbox_to_anchor=(.036, .82), ncol=3, frameon=False, labelcolor=INK)
    for y, line in zip([.10, .055], notes):
        fig.text(.045, y, line, color=INK)
    pdf.savefig(fig)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def figure(comparisons, groups, out):
    scales = sorted(groups.car_scale.unique())
    times = comparisons[comparisons.metric == "all_person_time_s"]
    with PdfPages(out / "high_demand.pdf") as pdf:
        fig, (left, right) = page("Tempo de viagem poupado por pessoa", scales)
        left.set_title("Segundos poupados face a S0", loc="left", weight="bold", color=INK)
        right.set_title("Diferença direta entre S1 e S2 (s)", loc="left", weight="bold", color=INK)
        for ax in (left, right):
            ax.axhline(0, color=INK, lw=1)
        for i, policy in enumerate(("bus_priority", "conditional")):
            label, color, marker = STYLES[policy]
            rows = times[(times.reference == "fixed") & (times.policy == policy)]
            left.errorbar(rows.car_scale + (i*2-1)*.0015, rows["mean"],
                          yerr=rows.upper - rows["mean"], fmt=marker, capsize=4,
                          ms=7, color=color, label=label)
        direct = times[times.reference == "conditional"]
        right.errorbar(direct.car_scale, direct["mean"], yerr=direct.family_upper-direct["mean"],
                       fmt="none", ecolor="#a4b8c5", capsize=6, lw=1.5)
        right.errorbar(direct.car_scale, direct["mean"], yerr=direct.upper-direct["mean"],
                       fmt="o", color=INK, ms=7, lw=2.2, capsize=3)
        save(fig, left, pdf, out / "comparison.png", [
            "À direita, valores positivos favorecem S1 e negativos favorecem S2. As barras escuras representam os IC individuais de 95%.",
            "As barras claras ajustam os quatro contrastes diretos pelo método de Bonferroni. Viagens concluídas com entrada a partir dos 900 s.",
        ])
        for name, title, measures, notes in [
            ("queues", "Filas por acesso", [("main_queue", "Via principal (veículos)"),
                                            ("side_queue", "Vias laterais (veículos)")],
             ["Em cada minuto e acesso, escolhe-se a via com a maior fila média. Os detetores sobrepostos nunca são somados.",
              "Médias dos acessos e minutos entre 900 e 4500 s, com igual peso por semente."]),
            ("service", "Atrasos e eficiência das intervenções",
             [("stop_delay_s", "Desvio médio nas paragens (s)"),
              ("person_min_per_activation", "Minutos-pessoa poupados por prioridade")],
             ["O desvio inclui o atraso inicial e pode ser negativo. O horário é sintético. S0 não concede prioridades.",
              "A eficiência usa o número de pessoas em S0 e as ativações na hora de análise. É uma razão descritiva, sem atribuição causal."]),
        ]:
            fig, axes = page(title, scales)
            for ax, (metric, heading) in zip(axes, measures):
                ax.set_title(heading, loc="left", weight="bold", color=INK)
                for policy, (label, color, marker) in STYLES.items():
                    data = groups[groups.policy == policy]
                    if data[metric].notna().any():
                        ax.plot(data.car_scale, data[metric], color=color, marker=marker, label=label)
                if ax.get_ylim()[0] > 0:
                    ax.set_ylim(bottom=0)
            save(fig, axes[0], pdf, out / f"{name}.png", notes)
