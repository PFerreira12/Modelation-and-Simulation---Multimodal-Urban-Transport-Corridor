"""Independent validation of six policy configurations against the fixed plan."""

from analysis.factorial import collect, contrasts, save
from experiments import run_combinations as experiment


def compare(runs):
    groups = {k: g.set_index("seed").sort_index() for k, g in runs.groupby("setup")}
    pairs = [("S0", k) for k in experiment.SETUPS if k != "S0"]
    pairs += [("S1", "S1_0"), ("S2", "S2_45_30"), ("S2", "S2_90_15"), ("S2", "S2_45_15")]
    pairs += [(s2, s1) for s2 in experiment.SETUPS if s2.startswith("S2")
              for s1 in ("S1", "S1_0")]
    return contrasts(groups, pairs, experiment.SEEDS, family=len(pairs))


def main():
    runs = collect(experiment, experiment.combined_command)
    runs = runs.assign(setup=runs.label, car_scale=.4)
    save("combinations", runs, compare(runs))


if __name__ == "__main__":
    main()
