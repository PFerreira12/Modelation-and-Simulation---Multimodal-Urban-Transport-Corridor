# Running experiments

How to run the corridor simulation (SUMO + Mesa) for one policy, demand level and seed, and how to run batches. You do not need to read the Mesa code. Every output file is described in [output_schema.md](output_schema.md).

## 1. Setup (once per machine)

```
conda env create -f environment.yml      # creates the "ms-corridor" environment
conda activate ms-corridor
python -m pytest tests/integration/test_cli_smoke.py   # installation check, under a minute
```

- `environment.yml` pins every version (Python 3.11, Mesa 3.3.1, SUMO / traci / sumolib 1.28.0). Use it on every machine: different SUMO versions give different results.
- SUMO itself comes from the `eclipse-sumo` package, which puts `sumo` and `netconvert` on the PATH of the activated environment. `SUMO_HOME` is **not** needed to run experiments; Gabriel's network build scripts need it.
- To update after a change of `environment.yml`: `conda env update -f environment.yml --prune`.

## 2. One run

```
python -m src.simulation.run --policy {fixed,bus_priority,conditional} --demand {normal,peak} --seed N [--network toy|boavista] [--end SECONDS] [--out FOLDER]
```

| Option | Meaning |
|---|---|
| `--policy` | `fixed` = S0 fixed signals, `bus_priority` = S1, `conditional` = S2. |
| `--demand` | `normal` (13:00-16:00) or `peak` (16:30-19:30). The allowed levels are listed in `config/scenarios.yaml`. |
| `--seed` | Run seed (SUMO and Mesa). Same configuration + same seed = identical results. |
| `--network` | Network configuration in `config/networks/`. Default from `config/scenarios.yaml` (currently `toy`). |
| `--end` | Shorter horizon in seconds (for quick tests); default from the network configuration. |
| `--out` | Results root; default `results/raw`. Each run writes `<out>/<policy>_<demand>_<seed>/` and overwrites a previous run with the same name. |
| `--config` | Another scenario file instead of `config/scenarios.yaml` (sensitivity analysis). |

Example: `python -m src.simulation.run --policy bus_priority --demand peak --seed 3`.

## 3. Batches (paired comparison)

For each seed, run all three policies on the same demand. The route file depends only on demand level and seed, never on the policy, so the comparison is paired (common random numbers).

PowerShell:

```
foreach ($seed in 1..20) { foreach ($demand in 'normal','peak') { foreach ($policy in 'fixed','bus_priority','conditional') {
    python -m src.simulation.run --policy $policy --demand $demand --seed $seed --network boavista
} } }
```

bash:

```
for seed in $(seq 1 20); do for demand in normal peak; do for policy in fixed bus_priority conditional; do
    python -m src.simulation.run --policy $policy --demand $demand --seed $seed --network boavista
done; done; done
```

Runs are independent processes, so several can run in parallel (one per CPU core), for example with separate terminals per seed range. The number of replications should come from pilot runs, as the proposal says.

## 4. Networks and demand

| Network | Configuration | Status |
|---|---|---|
| `toy` | `config/networks/toy.yaml`, files in `tests/fixtures/toy_corridor/` | Development and tests only. **Never report its results.** |
| `boavista` | `config/networks/boavista.yaml`, Gabriel's network | **Provisional.** The current network has no signalised intersections (see the file header), so S1/S2 results are not meaningful yet. Usable for runtime checks only. |

**Demand for `boavista` (interim).** The route files are generated, not committed. Create them once (and again after Gabriel changes his generator):

```
python -m src.simulation.interim_demand --scale normal=0.6 --scale peak=0.7
```

This runs Gabriel's `make_routes.py` on a copy of his inputs and writes `data/demand/boavista/boavista_{normal,peak}.rou.xml` plus a `manifest.json` with the scales used. The scales are placeholders (team question Q3). Pedro's own demand generator can replace these files: the network configuration only needs `route_file:` to point at a file per demand level, with an optional `{seed}` placeholder.

Note: Gabriel's flows use `vehsPerHour` (evenly spaced insertions). With these files, the seed changes driver behaviour but not the arrival pattern (team question Q2).

## 5. Runtime

Measured on 2026-11-23 on André's laptop (Windows 11), one run at a time:

| Run | Simulated | Wall time |
|---|---|---|
| Toy, any policy | 1,800 s | about 25-30 s |
| Gabriel's net, SUMO alone (no Mesa) | 4,500 s | 11 s |
| Gabriel's net, S0 through Mesa | 4,500 s | 211 s |
| Gabriel's net, S1 through Mesa (53 controlled lights) | 4,500 s | 248 s |

Most of the time goes into the per-step TraCI reads (buses, signals, detectors), not into SUMO. Rough budget: about 4 min per run for 4,500 s simulated, so 3 policies x 2 demand levels x 20 seeds = 120 runs is about 8 h on one core, or about 2 h with 4 runs in parallel. The D1 windows (3 h each) will be about 2.4 times longer per run. If that is too slow, the Mesa side can switch to TraCI subscriptions (not done yet).

## 6. What to check in every run

- `statistics.xml`: `<teleports total="0" ...>`; teleports mean gridlock and must be reported.
- `run_meta.json`: `buses_unfinished` (bus trips cut by the horizon) and `final_drift_s` (should be about 0).
- A `WARNING` in the console about S2 means the conditional policy cannot act at some lights: there is no reference timetable or no monitored cross street.

## 7. Where things are

| What | Where |
|---|---|
| Policy, safety and S2 parameters, queue definition, demand levels | `config/scenarios.yaml` |
| Network IDs: controlled lights, monitored approaches, bus types, timetable, horizon | `config/networks/<network>.yaml` |
| Reference bus timetables | `config/timetables/<network>_<demand>.csv` |
| Results | `results/raw/` (not committed) |
