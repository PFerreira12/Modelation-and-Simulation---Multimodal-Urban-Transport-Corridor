# Guide for the experiments

> For the completed experiments and outstanding research questions, see the [review for Pedro](guide_review.md) (Portuguese). The original handover follows.

For Pedro. This page says what the three policies do, what you can change, how to run and compare setups, and what is left to do. You do not need to know Mesa.

First, once per machine:

```
conda env update -f environment.yml --prune      # or: conda env create -f environment.yml
conda activate ms-corridor
python build_and_run.py                          # half a minute; must end with "Everything works"
```

More detail: [running_experiments.md](running_experiments.md) (commands), [output_schema.md](output_schema.md) (every output column), [ODD.md](ODD.md) (how the model works, and the results of the final check in section 10).

## 1. What the three policies do

- **S0** (`fixed`): the signals follow their fixed plan.
- **S1** (`bus_priority`): every bus that is close to a signal asks for priority. Close means that it arrives in less than `detection.detection_eta_s`, now 20 s. If several buses approach the same intersection, the first to arrive asks.
- **S2** (`conditional`): like S1, but a bus may ask only if it meets both conditions:
  1. it is late by more than `conditional.delay_threshold_s`, now 30 s;
  2. on every road that would have to wait, the queue on the busiest lane is shorter than `conditional.queue_threshold_veh`, now 8 vehicles. At pedestrian crossings there is no queue to check.

  If another bus needs the opposite green at the same time, the rule in `conditional.competition`, now delay_only, decides: the bus with the longer delay wins, and equal delays go to the first to arrive. If the winner does not meet the two conditions, nobody gets priority.

A request can do two things: make the green of the bus longer (by at most `safety.max_extension_s`, now 10 s), or end the green of the other road or of the pedestrians earlier. The same intersection starts at most one priority every `safety.lockout_s`, now 90 s.

**You are free to change all of this**: conditions, thresholds and competition rule. No setting can create conflicting greens or cut a pedestrian green below the time that pedestrians need.

## 2. The settings you can change

All of them are in `config/scenarios.yaml`. The name is `section.setting`, as you write it after `--set`.

- **Accepted** is the range the program allows. It only stops typing mistakes and unsafe values.
- **Try** is our suggestion for experiments. It has no source.
- **If you raise it** says what we expect. We did not test these effects, unless the text says so. Lowering a value does the opposite.
- **[A]** marks an assumption: a value without a source. *Handbook* is the TSP Handbook (2005), listed in [ODD.md](ODD.md).

| Setting | Now | Unit | Accepted | Try | If you raise it | Source |
|---|---|---|---|---|---|---|
| `demand.low.car_scale` | 0.24 | share of the full car volume | 0.05 to 1 | 0.20 to 0.45 | More cars, longer queues. Above about 0.45 expect teleports. | [A] 60 % of peak |
| `demand.normal.car_scale` | 0.32 | share | 0.05 to 1 | 0.20 to 0.45 | Same | [A] 80 % of peak |
| `demand.peak.car_scale` | 0.40 | share | 0.05 to 1 | 0.20 to 0.45 | Same | `gabriel_sumo_osm/REPORT.md`, D-2 |
| `demand.low.initial_delay_s` | off | s | -600 to 1800 | off, or mean up to 90 | More buses are late, so S2 acts more. S0 and S1 traffic does not change. | [A] |
| `demand.normal.initial_delay_s` | {kind: normal, mean: 15, sd: 15, min: 0, max: 120} | s | -600 to 1800 | off, or mean up to 90 | Same | [A] |
| `demand.peak.initial_delay_s` | {kind: normal, mean: 45, sd: 45, min: 0, max: 240} | s | -600 to 1800 | off, or mean up to 90 | Same. With `off`, S2 gives 20 priorities per run instead of 128 (tested). | [A] |
| `demand.low.load_pax` | {kind: normal, mean: 7, sd: 3.5, min: 0, max: 85} | passengers | 0 to 200 | mean 5 to 40 | Nothing in the current results (see below) | [A]; maximum: STCP 2024 |
| `demand.normal.load_pax` | {kind: normal, mean: 13, sd: 6.5, min: 0, max: 85} | passengers | 0 to 200 | mean 5 to 40 | Same | Mean and maximum: STCP 2024. Spread: [A] |
| `demand.peak.load_pax` | {kind: normal, mean: 26, sd: 13, min: 0, max: 85} | passengers | 0 to 200 | mean 5 to 40 | Same | [A]; maximum: STCP 2024 |
| `detection.detection_eta_s` | 20 | s | 0 to 60 | 10 to 30 | Buses ask earlier. There is more time to act, but the arrival is harder to predict. | [A]; Vancouver uses 15 s (Handbook, p. 146) |
| `detection.v_min_mps` | 1.0 | m/s | 0.1 to 10 | 0.5 to 2 | Slow and stopped buses ask from farther away. | [A] |
| `detection.clearance_margin_s` | 2.0 | s | 0 to 10 | 0 to 5 | Extensions get longer, and more are refused because they would exceed the maximum. | [A] |
| `safety.min_green_s` | 8 | s | 5 to 30 | 5 to 12 | The green of the other road can be cut less. The pedestrian minimum always applies too. | Real plan in Porto (Vilarinho et al. 2017) |
| `safety.max_extension_s` | 10 | s | 0 to 30 | 5 to 20 | More buses still pass on the same green. The other road waits longer. | AC Transit, Oakland (Handbook, p. 101) |
| `safety.max_cross_red_s` | 90 | s | 30 to 180 | 90 to 120 | Almost nothing: this limit refused less than one request per run (tested). | [A] one signal cycle |
| `safety.lockout_s` | 90 | s | 0 to 900 | 0 to 180 | Fewer priorities. A lower value gives more, but the signals have less time to return to their schedule. | One cycle; recovery takes one or two (Handbook, p. 22) |
| `safety.cycle_recovery` | true | | true, false | both | With `false`, a priority shifts the signals of that intersection for good, and they lose the coordination with their neighbours. | [A] own rule |
| `conditional.use_delay` | true | | true, false | both | With `false`, buses that are not late may ask too. | Project proposal |
| `conditional.delay_threshold_s` | 30 | s | 0 to 600 | 0 to 120 | Fewer buses may ask. S2 gets closer to S0. | TriMet, Portland (Handbook, p. 159) |
| `conditional.use_queue` | true | | true, false | both | With `false`, long queues no longer stop a priority. | Project proposal |
| `conditional.queue_threshold_veh` | 8 | vehicles | 0 to 50 | 4 to 12 | Fewer requests are refused, almost only at one intersection (G17). | Derived: what one lane lets pass in the shortest side green |
| `conditional.use_load` | false | | true, false | both | With `true`, only buses above the next threshold may ask. The results then depend on the assumed passengers. | Optional condition |
| `conditional.load_threshold_pax` | 13 | passengers | 0 to 200 | 5 to 30 | Fewer buses may ask. No effect while `use_load` is `false`. | Mean load, STCP 2024 |
| `conditional.competition` | delay_only | | delay_only, delay_x_load, first_come, off | all | See section 5, experiment 5. | [A] own rule |
| `queue.detector_period_s` | 60 | s | 1 to 3600 | leave | Longer intervals in `detectors.xml`. The traffic does not change. | Own choice |
| `queue.halting_speed_mps` | 1.3889 | m/s | 0.1 to 5 | leave | More vehicles count as standing. Queues look longer, for S2 and in the results. | SUMO default (5 km/h) |
| `queue.halting_time_s` | 1.0 | s | 0 to 60 | leave | Fewer vehicles count as standing. | SUMO default |
| `queue.jam_gap_m` | 10.0 | m | 1 to 50 | leave | Vehicles farther apart count as one queue. | SUMO default |
| `queue.vehicle_spacing_m` | 7.0 | m | 5 to 15 | leave | S2 assumes that short detectors hold fewer cars. | Car length and gap in the route file |

**Initial delay and passengers.** The other ways to write them are `{kind: constant, value: 30}`, `{kind: uniform, min: 0, max: 60}` and `off`. Values outside the limits of a normal distribution are moved to the limit, so the real mean is a little higher than the one you write.

**Passengers do not affect any current result.** S2 does not look at them, because `use_load` is `false` and the rule is `delay_only`. We checked it: without passengers, S2 gives exactly the same trips and decisions. They are there so that you can calculate passenger-weighted travel time (section 6).

## 3. What not to change, and why

| Do not change | Why |
|---|---|
| `config/signals/` | Says which lights belong together and how long pedestrians need. A mistake can create unsafe signals. The file is generated; a test compares it with the network. |
| `controlled_groups`, `buses`, `step_length_s` and the paths in `config/networks/boavista.yaml` | They are the names used inside the SUMO network. With wrong names, buses or signals are missed. |
| `src/model/agents/tls_controller.py`, `src/model/signal_groups.py`, `src/integration/`, `src/simulation/signal_audit.py` | They keep the signals safe and check them after every run. |
| `gabriel_sumo_osm/` | The network and the signal plans. If they change, the demand and `config/signals/` must be generated again, and all runs repeated. |
| The versions in `environment.yml` | Another SUMO version can give other results. Never mix versions in one comparison. |

If a run ends with "Unsafe signals", do not use it, and tell us.

If you write your own route file (`route_file:` in the YAML), do not use `until` at bus stops: SUMO would hold early buses there and hide the time that priority saves.

## 4. Run a setup, label it, compare it

**Run.** Change a setting with `--set` and give the setup a name with `--label`:

```
python -m src.simulation.run --policy conditional --demand peak --seed 1 --label delay60 --set conditional.delay_threshold_s=60 --set simulation.backend=libsumo
```

- The results go to `results/raw/boavista/delay60/conditional_peak_1/`.
- `libsumo` is about 6 times faster and gives the same results. It needs no label.
- **One label holds one setup.** The program stops if a label already has runs with other settings, and lists the differences.
- After changing a `car_scale`, build the demand with the same change: `python -m src.simulation.build_demand --set demand.peak.car_scale=0.45`.

**The two setups of the final check** (120 runs, about 30 minutes):

- `default`: the batch in [running_experiments.md](running_experiments.md), section 3.
- `no_initial_delay`: S2 at the three levels, with `--label no_initial_delay --set demand.low.initial_delay_s=off --set demand.normal.initial_delay_s=off --set demand.peak.initial_delay_s=off`.

**Compare.** This makes one table of all labels, with one row per run:

```
python -m src.simulation.summarise results/raw/boavista
```

- Compare runs with the **same demand level and seed**: they have the same vehicles. Calculate the difference for each seed, then the mean and the interval of these differences.
- The settings of `detection`, `safety` and `conditional` do not change S0. You can always compare with the S0 runs of `default`.
- Check `signals_safe` (must be `True`) and `teleports` (report them; look at the median too if there are any).
- `bus_time_loss_s` and `car_time_loss_s` do not include the time a vehicle waits to enter the network.

## 5. Experiments, in the order we suggest

Use at least the 10 seeds of the final check. This is the pattern (PowerShell); change the label, the setting and the policies:

```
foreach ($seed in 1..10) { foreach ($policy in 'bus_priority','conditional') {
    python -m src.simulation.run --policy $policy --demand peak --seed $seed --label lockout45 --set safety.lockout_s=45 --set simulation.backend=libsumo
} }
```

The same in bash:

```
for seed in $(seq 1 10); do for policy in bus_priority conditional; do
    python -m src.simulation.run --policy $policy --demand peak --seed $seed --label lockout45 --set safety.lockout_s=45 --set simulation.backend=libsumo
done; done
```

These 20 runs take about 5 minutes.

| | Experiment | Values to try | Policies | Why |
|---|---|---|---|---|
| 1 | `safety.lockout_s` | 0, 45, 180 | S1, S2 | At peak it leaves about 51 bus passages per run without priority in S2, and about 128 in S1. |
| 2 | `conditional.delay_threshold_s`, with and without initial delay | 0, 15, 60, 120 | S2 | Decides which buses may ask. The assumed initial delay changes S2 a lot, so always show both cases. |
| 3 | `safety.max_extension_s` | 5, 15, 20 | S1, S2 | At peak, about 11 bus passages per run in S2 and 15 in S1 get no priority after a refusal because 10 s are not enough. |
| 4 | `detection.detection_eta_s` | 10, 15, 30 | S1, S2 | An assumption that both policies depend on. |
| 5 | `conditional.competition` | delay_x_load, first_come, off | S2 | Expect small differences. At peak the rule chooses between two late buses only about 3 times per run. |

A bus passage is one bus at one intersection. It can be refused for several reasons, so these numbers overlap. The minimum green also stops many passages at peak (about 59 per run in S2 and 86 in S1). It is not in the list, because at these places it is the time that pedestrians need, which must not change.

For experiment 2 without initial delay, add `--set demand.peak.initial_delay_s=off` and use another label, for example `delay60_no_initial_delay`.

**Your own competition rule.** A rule gives each bus a score, and the higher score wins. Add a function to `src/model/policies/competition.py`:

```python
def most_passengers(bus: BusState, request: PriorityRequest) -> float:
    """Passengers on board; 0 if unknown."""
    return float(bus.load_pax or 0)
```

Then add the line `"most_passengers": most_passengers,` to `RULES` in the same file, and run with `--label most_passengers --set conditional.competition=most_passengers`. The safety rules stay the same whatever the rule says.

**Report the results as they are.** In the final check S1 is better than S2 for buses and for cars at all three demand levels. This is a finding, not an error to fix. Do not choose the settings of S2 to hide it.

## 6. What is left for you to do

- **Passenger-weighted travel time.** Nothing calculates it yet. Mean = sum of (travel time × people) / sum of people.
  - Buses: `travel_time_s` and `load_pax` in `bus_trips.csv`.
  - Cars: `duration` in `tripinfo.xml`, times the people per car. The project has no value for people per car: you need one with a source.
  - Leave out trips that start before 900 s (the warm-up).
  - `summary.csv` has only means per run, so you need the full output of the runs.
- **Statistics.** `summarise` gives no confidence intervals or tests. The intervals in [ODD.md](ODD.md), section 10, are 95 % t intervals of the 10 differences per seed. You can repeat them from `summary.csv`.
- **Plots.** None exist yet.
- **Sensitivity runs.** The experiments of section 5, and other values of `car_scale`.
- **Warm-up.** The 900 s are an assumption. Check them, for example with `summary.xml`.

The `summary.csv` of the final check comes to you separately, because results are not in git.

## 7. Known limitations

- **The bus timetable is synthetic.** It comes from a SUMO run without cars, not from STCP. Some lines are always late at the same stops, even without initial delay.
- **How often S2 acts depends mostly on the assumed initial delay.** Show S2 with and without it.
- **The demand levels are the same morning traffic, scaled.** They are not different times of the day. The bus frequency is always the same, and the initial delay and the passengers change together with the cars.
- **There is no MetroBus.** This is a difference from the proposal.
- **Gridlock is possible at high demand.** Count the teleports. One known place is the Rotunda, where two buses side by side can each need the lane of the other.
- **Traffic volumes and signal plans are modelled, not measured.**
- **S0 differs from the numbers in `gabriel_sumo_osm/REPORT.md`**, because we removed the waiting times at bus stops and corrected one signal.
- **Queue detectors of one intersection can overlap.** Take the busiest lane; never add them up.

The full list is in [ODD.md](ODD.md), section 9.
