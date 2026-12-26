# Reproducing the Boavista baseline

Run these commands from the repository root in the project environment (Python 3.11 and the pinned packages in requirements.txt).

```bash
python -m experiments.run_baseline --jobs 4
python -m analysis.compare_baseline
```

The first command rebuilds demand and the timetable. It launches a separate libsumo process per run, with at most four running at once. Choose a lower worker count if memory is limited. The output folder must be empty or absent. To preserve an existing batch, choose a new directory for both commands.

```bash
python -m experiments.run_baseline --out results/raw/baseline_repeat
python -m analysis.compare_baseline results/raw/baseline_repeat
```

## Design

For each seed from 1 through 10 and each demand level (low, normal, peak), run S0, S1 and S2 with the default settings, then S2 with initial delays disabled for all levels. Low demand already has initial delays disabled, so the two low-demand S2 runs provide a reproducibility check. The horizon is 4500 s. The summary includes finished trips that departed at or after 900 s.

## Outputs

- `results/raw/baseline/boavista/<label>/<policy>_<demand>_<seed>/` contains the [per-run files](output_schema.md), including the trips needed for passenger weighting.
- `results/raw/baseline/summary.csv` contains the 120 run summaries. An incomplete or unsafe batch fails validation. Keep each batch separate when summarising.
- `results/raw/baseline/comparison.csv` contains the 12 group means and paired comparisons against S0. For each vehicle type, positive savings mean lower mean SUMO time loss. The two-sided 95% Student interval is the mean of ten paired differences plus or minus 2.262157 times their sample standard error. Each seed has equal weight. The file also reports the number of teleports and how many seeds had any.

Compare with [ODD section 10](ODD.md#10-findings). These comparisons concern completed vehicle trips. They exclude waiting to enter the network. The demand levels scale the morning scenario, and the timetable and initial delays are synthetic.
