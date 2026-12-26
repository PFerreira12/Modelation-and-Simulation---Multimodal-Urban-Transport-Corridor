# Running experiments

How to run the corridor simulation (SUMO + Mesa) for one policy, demand level and seed, and how to run batches. You do not need to read the Mesa code. Every output file is described in [output_schema.md](output_schema.md), and the model itself in [ODD.md](ODD.md). To check in one command that everything works, see [how_to_build_and_run.md](how_to_build_and_run.md).

## 1. Setup (once per machine)

```
conda env create -f environment.yml      # creates the "ms-corridor" environment
conda activate ms-corridor
python -m pytest tests/integration/test_cli_smoke.py   # installation check, under a minute
```

- **Everyone must use the versions in `environment.yml`** (Python 3.11, Mesa 3.3.1, SUMO / traci / sumolib 1.28.0). Another SUMO version can give other results for the same run: with an earlier signal plan at peak, seed 42, SUMO 1.28 gave 118 s mean car time loss and 1 teleport, and 1.29 gave 102 s and none.
- **Never mix results from different SUMO versions.** A run stops if SUMO is not the pinned version. `--any-sumo-version` runs anyway, for example to test an upgrade. Such runs need their own label, and `summarise` refuses to put two versions in one table.
- SUMO itself comes from the `eclipse-sumo` package, which puts `sumo` and `netconvert` on the PATH of the activated environment. `SUMO_HOME` is **not** needed to run experiments, only to rebuild the network (`gabriel_sumo_osm/HOW_TO_RUN.md`).
- To update after a change of `environment.yml`: `conda env update -f environment.yml --prune`.

## 2. One run

```
python -m src.simulation.build_demand      # once per machine, see section 4
python -m src.simulation.run --policy conditional --demand peak --seed 1
```

| Option | Meaning |
|---|---|
| `--policy` | `fixed` = S0 fixed signals, `bus_priority` = S1, `conditional` = S2. |
| `--demand` | `low`, `normal` or `peak`: the levels in `config/scenarios.yaml`. |
| `--seed` | Run seed (SUMO and Mesa). Same configuration + same seed = identical results. Section 3 says what it changes. |
| `--set KEY=VALUE` | Change one setting of `config/scenarios.yaml` for this run. Repeat it for more settings. Needs `--label`, except for `simulation.backend` and `simulation.sumo_binary` (section 5). |
| `--label` | Name of the setup, for example `delay60`. It is the folder of its results. Default: `default`. |
| `--network` | Network configuration in `config/networks/`. Default: `boavista`. |
| `--end` | Shorter horizon in seconds, for quick tests. Needs `--label`. |
| `--config` | Another scenario file instead of `config/scenarios.yaml`. Needs `--label`. |
| `--out` | Results root. Default: `results/raw`. |
| `--any-sumo-version` | Run although SUMO is not the version in `environment.yml` (section 1). |

Results go to `results/raw/<network>/<label>/<policy>_<demand>_<seed>/`. Running the same setup again replaces its files.

### Change a setting

Edit `config/scenarios.yaml`, or leave the file alone and use `--set` with a label:

```
python -m src.simulation.run --policy conditional --demand peak --seed 1 --label delay60 --set conditional.delay_threshold_s=60
python -m src.simulation.run --policy conditional --demand peak --seed 1 --label on_time --set demand.peak.initial_delay_s=off
```

- The name is `section.setting`, as in the YAML. Put quotes around values with spaces: `--set "demand.peak.load_pax={kind: uniform, min: 0, max: 40}"`.
- Every number has an accepted range, shown in the YAML. A value outside it, or a misspelt name, stops the run with a message.
- **One label holds one setup.** Every run saves all its settings in `config_resolved.yaml`. If a label already has runs with other settings, network files or SUMO version, the run stops and lists the differences. Use another label, or delete the old folder.
- After changing a setting in the YAML, the label `default` still holds the old runs. Delete them or use a new label.
- To repeat an old run exactly: `--config <its folder>/config_resolved.yaml --label NAME`, with the same policy, demand and seed.

### Compare runs

```
python -m src.simulation.summarise results/raw/boavista
```

This writes `summary.csv` in that folder, with one row per finished run: mean time loss and travel time of buses and cars, priorities, teleports and signal safety. It gives no confidence intervals.

## 3. Batches (paired comparison)

For each seed, run all three policies on the same demand. The comparison is then paired (common random numbers):

- The seed changes when cars arrive, how drivers behave, and the initial delay and passengers of each bus. Buses depart at the same times in every seed.
- For one seed, the three policies get the same vehicles, planned to start at the same times.

The batches use `libsumo`: the 90 runs below take about 25 minutes one after the other, against 2 h 40 min with `traci`. The results are the same (section 5).

PowerShell:

```
foreach ($seed in 1..10) { foreach ($demand in 'low','normal','peak') { foreach ($policy in 'fixed','bus_priority','conditional') {
    python -m src.simulation.run --policy $policy --demand $demand --seed $seed --set simulation.backend=libsumo
} } }
```

bash:

```
for seed in $(seq 1 10); do for demand in low normal peak; do for policy in fixed bus_priority conditional; do
    python -m src.simulation.run --policy $policy --demand $demand --seed $seed --set simulation.backend=libsumo
done; done; done
```

Runs are independent processes, so several can run in parallel (one per CPU core), for example with separate terminals per seed range. Choose the number of seeds from a few pilot runs: more seeds make the confidence intervals narrower.

## 4. Networks and demand

| Network | Configuration | Use |
|---|---|---|
| `boavista` | `config/networks/boavista.yaml`, network files in `gabriel_sumo_osm/` | All experiments. |
| `toy` | `config/networks/toy.yaml`, files in `tests/fixtures/toy_corridor/` | Development and tests only. **Never report its results.** |

**Demand for `boavista`.** The route files are generated, not committed. Create them once, and again after changing a `car_scale` or updating the network (a run stops and shows the command if they are missing or outdated):

```
python -m src.simulation.build_demand
```

With `--set`, give both commands the same change, for example `--set demand.peak.car_scale=0.45`.

The levels are in `config/scenarios.yaml` (`demand:`). To use your own route file for a level, give it `route_file:` instead of `car_scale:`; `{seed}` in the path is replaced by the run seed.

The generated car flows use `probability`: in every second a car may arrive, so arrivals are irregular and change with the seed. The number of cars also changes a little from seed to seed. In your own route file, flows with `vehsPerHour` arrive at even intervals, the same for every seed.

## 5. Runtime, and watching a run

| Setting | One run of 4,500 s on `boavista` (Windows 11 laptop) | Use |
|---|---|---|
| `simulation.backend=traci` (default) | about 106 s | Needed to show the traffic |
| `simulation.backend=libsumo` | about 15 s | Batches |

The results are identical. These settings only say how SUMO is started, so they need no label, and runs with either can share one.

To watch the traffic in a window:

```
python -m src.simulation.run --policy bus_priority --demand peak --seed 1 --set simulation.sumo_binary=sumo-gui
```

1. In the window, set **Delay** to about 50 ms. With 0 the traffic runs too fast to follow.
2. Press the green play button. The run waits for it.
3. At the end, close the window. The result files are only complete after that.

`sumo-gui` does not work with `libsumo`; the run stops with a message.

## 6. What to check in every run

- `statistics.xml`: `<teleports total="0" ...>`. A teleport is a vehicle that was stuck for 300 s and that SUMO moved ahead. Always report them; many of them mean gridlock.
- `run_meta.json`: `buses_unfinished` (bus trips cut by the horizon) and `final_drift_s` (should be about 0).
- `run_meta.json`: every value of `signal_audit` must be 0. If not, the run ends with "Unsafe signals": do not use it.
- A `WARNING` in the console about S2 names the places where S2 cannot act, or where it uses a lower queue threshold because the detector is short.

## 7. Where things are

| What | Where |
|---|---|
| Policy, safety and S2 parameters, queue definition, demand levels | `config/scenarios.yaml` |
| Network: controlled signal groups, bus types, timetable, horizon, warm-up | `config/networks/<network>.yaml` |
| Lights of each signal group, pedestrian minimum greens, queue detectors | `config/signals/<network>.yaml` (generated, do not edit) |
| Reference bus timetable | `data/demand/boavista/timetable.csv` (generated); toy: `config/timetables/` |
| Results | `results/raw/` (not committed) |
