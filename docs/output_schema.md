# Output schema of one simulation run

Every run of `python -m src.simulation.run` writes one folder:

```
results/raw/<network>/<label>/<policy>_<demand>_<seed>/
```

for example `results/raw/boavista/default/bus_priority_peak_7/`. A label holds one setup (see [running_experiments.md](running_experiments.md)). The policy is `fixed` (S0), `bus_priority` (S1) or `conditional` (S2). The demand is a level of `demand:` in `config/scenarios.yaml`: `low`, `normal` or `peak`.

Units everywhere: seconds (s), metres (m), metres per second (m/s), vehicles (veh), passengers (pax). Times are simulation times in seconds from the start of the run. In CSV files an empty cell means "unknown / not applicable", and floats are rounded to 3 decimals.

| File | Written by | One row / element per | Main use |
|---|---|---|---|
| `tripinfo.xml` | SUMO | finished vehicle trip (cars and buses) | travel time, waiting time, delay, throughput |
| `summary.xml` | SUMO | simulation step | vehicles in network over time, congestion profile |
| `statistics.xml` | SUMO | run | totals, **teleports** (gridlock indicator) |
| `detectors.xml` | SUMO | detector x 60 s interval | **queues** (mean, max, cumulative) |
| `bus_trips.csv` | Mesa | finished bus trip | bus travel time and delay against the reference |
| `bus_stops.csv` | Mesa | bus stop visit | dwell, schedule delay at stops |
| `policy_log.csv` | Mesa | controller decision | priority activations, denials and reasons |
| `run_meta.json` | Mesa | run | parameters, seed, versions: reproducibility. Written last: a folder without it is an unfinished run |
| `config_resolved.yaml` | Mesa | run | all settings of the run, after `--set` |
| `signals.xml` | SUMO | signal change of one controlled light | what the lights really did (basis of the safety audit) |
| `detectors.add.xml`, `signals.add.xml` | Mesa | | what SUMO was asked to record (inputs, kept for traceability) |

---

## SUMO files

The full attribute lists are in the SUMO documentation (version 1.28.0):

- [TripInfo](https://sumo.dlr.de/docs/Simulation/Output/TripInfo.html)
- [Summary](https://sumo.dlr.de/docs/Simulation/Output/Summary.html)
- [Lanearea detectors (E2)](https://sumo.dlr.de/docs/Simulation/Output/Lanearea_Detectors_%28E2%29.html)

The attributes most relevant to the project are listed below.

### `tripinfo.xml`

One `<tripinfo>` per vehicle that finished its trip. SUMO's documentation says: "vehicles that have not arrived at simulation end (i.e. due to option --end) generate no output". Unfinished trips are therefore missing, and their count matters at high demand.

Definitions are quoted from the SUMO TripInfo page (checked 2026-11-23):

| Attribute | Unit | Meaning |
|---|---|---|
| `id` | | Vehicle ID. Flow vehicles are `<flowID>.<n>`, so the flow name tells the origin-destination (for example `car_main_EB.12`, `BoavistaW_to_Franca_main.3`; flows that start in the warm-up end in `_warmup`). |
| `vType` | | Vehicle type (the documentation writes `vtype`; SUMO 1.28 writes `vType`). Buses are the types listed under `buses.vtypes` in `config/networks/<network>.yaml` (toy: `bus`, `metrobus`; Boavista: `bus`). |
| `depart` | s | "The real departure time (the time the vehicle was inserted into the network)". |
| `arrival` | s | "The time the vehicle reached his destination at". |
| `duration` | s | "The time the vehicle needed to accomplish the route": **travel time**. |
| `departDelay` | s | "The time the vehicle had to wait before it could start his journey" (insertion backlog). |
| `routeLength` | m | "The length of the vehicle's route". |
| `waitingTime` | s | "The time in which the vehicle speed was below or equal 0.1 m/s (scheduled stops do not count)". |
| `waitingCount` | | "The number of times the vehicle speed went below or equal 0.1 m/s". |
| `stopTime` | s | "The time in which the vehicle was taking a planned stop" (bus dwell). |
| `timeLoss` | s | "The time lost due to driving below the ideal speed" (scheduled stops do not count): **delay**. |

### `detectors.xml` (queues)

One `<interval>` per detector and 60 s interval. There is one detector per car lane of every monitored approach. It ends at the stop line and goes up to 150 m upstream, or to the previous signal group if that is closer. The name tells the place: `G17_side_1_lane2` is group G17, side street, first approach, second lane from the right. On the toy corridor it is `J1_EB_lane1`. The layout (lanes, length, phase that serves the approach) is in `config/signals/<network>.yaml`.

Detectors of one group can overlap, because one intersection has several lights in a row. **Compare them or take the longest queue; never add them up.** To describe an approach, take its busiest lane, as the policies do.

**Queue definition (one for the whole project).** A queue is the number of vehicles standing in a jam on the detector. A vehicle is halting when it is slower than 5 km/h for at least 1 s, and belongs to a jam if it is at most 10 m behind the next halting vehicle. The queue of an approach is that of its busiest lane. A bus dwelling at a stop on the lane counts as well, because it stands on the lane. The thresholds are in `config/scenarios.yaml` (`queue:`).

| Attribute | Unit | Meaning |
|---|---|---|
| `id` | | Detector ID, for example `G17_side_1_lane2`. |
| `begin`, `end` | s | Interval. |
| `maxJamLengthInVehicles` | veh | "The length of the longest jam recognized during the interval duration", in vehicles: **maximum queue** in the interval. If two separate jams stand on one detector (for example a bus at a stop behind the queue at the light), only the longer one counts here. |
| `jamLengthInVehiclesSum` | veh | "The sum of all lengths of all jams recognized during the interval", in vehicles, added over the simulation steps: basis for **cumulative queueing**. Divided by the number of steps in the interval (120 for 60 s at 0.5 s) it is the **mean queue**. It equals the live readings used by the S2 policy, added up (checked by `tests/integration/test_queues.py`). |
| `maxJamLengthInMeters`, `jamLengthInMetersSum` | m | The same in metres; "this includes the gaps between jammed vehicles". |
| `meanHaltingDuration` | s | "The mean halting duration of vehicles that entered the area and are still inside or have left the area within the reported interval." |
| `startedHalts` | | "The number of started halts" in the interval. |

Quotes are from the SUMO E2 documentation (checked 2026-11-10). For any other attribute (for example the `mean...` variants), read its definition on that page before using it.

### `statistics.xml`

Run totals. Check `<teleports total=...>` in every run: a teleport means a vehicle was stuck for 300 s and SUMO moved it forward (gridlock). Report the count; do not hide it.

### `summary.xml`

One `<step>` per simulation step. The definitions below are quoted from the SUMO Summary page:

- `running`: "Number of vehicles that were running within the reported time step".
- `waiting`: vehicles "waiting for insertion (could not be inserted) within the reported time step".
- `arrived`: "Number of vehicles that have reached their destination so far".
- `halting`: vehicles "with speed below 0.1m/s (which are not waiting at a <stop>)".
- `meanSpeed`: "The mean speed over all vehicles in the network (which are not waiting at a <stop>)", in m/s.
- `meanTravelTime`: "The mean travel time of all vehicles that have left the simulation within the previous and the reported time", in s; -1 before the first arrival.

The file is useful for the warm-up analysis (Welch's method) and for congestion over time.

---

## Mesa files

### `bus_trips.csv`

One row per bus trip that finished before the horizon. The number of buses still running at the horizon is in `run_meta.json` (`buses_unfinished`).

| Column | Unit | Meaning |
|---|---|---|
| `bus_id` | | SUMO vehicle ID (same as `tripinfo.xml`). |
| `line_id` | | Bus line (`line` attribute in the route file). |
| `line_type` | | `bus` or `metrobus`. |
| `planned_departure_s` | s | When the bus should have entered according to its schedule: actual insertion minus insertion delay minus `initial_delay_s`. |
| `entry_time_s` | s | Actual insertion time (= tripinfo `depart`). |
| `exit_time_s` | s | Time the bus left the network (= tripinfo `arrival`). |
| `travel_time_s` | s | `exit_time_s - entry_time_s` (= tripinfo `duration`). |
| `planned_travel_time_s` | s | Reference travel time of the line from the timetable; empty without a reference. **Always empty on the Boavista network**: its timetable has times for the stops only. |
| `total_delay_s` | s | `exit_time_s - (planned_departure_s + planned_travel_time_s)`: positive = late. Empty without a reference, so **always empty on the Boavista network**; use `schedule_delay_s` in `bus_stops.csv` or `timeLoss` in `tripinfo.xml` there. |
| `stops_served` | | Number of stops where the bus dwelt. |
| `load_pax` | pax | Passengers on board during the whole trip, drawn per bus (`load_pax` of the demand level); empty if switched off. Use for passenger-weighted travel time. |
| `initial_delay_s` | s | How late the bus already was when it entered, drawn per bus (`initial_delay_s` of the demand level). It only moves the schedule back: `travel_time_s` does not include it. |

The initial delay and the load depend only on the seed and the bus ID, so a bus has the same values under every policy.

Example (toy corridor, S1, normal, seed 1):

```
bus_id,line_id,line_type,planned_departure_s,entry_time_s,exit_time_s,travel_time_s,planned_travel_time_s,total_delay_s,stops_served,load_pax,initial_delay_s
bus_M1.0,M1,metrobus,37.853,62.0,180.5,118.5,218.0,-75.353,2,15,22.147
```

### `bus_stops.csv`

One row per completed bus stop visit, in order of departure.

| Column | Unit | Meaning |
|---|---|---|
| `bus_id`, `line_id`, `line_type` | | As in `bus_trips.csv`. |
| `stop_id` | | SUMO bus stop ID. |
| `planned_arrival_s` | s | Reference arrival time at this stop; empty without a reference. On the Boavista network the reference is **synthetic, not the STCP timetable** (see below). |
| `arrival_s`, `departure_s` | s | Actual arrival at and departure from the stop. |
| `dwell_s` | s | `departure_s - arrival_s`. |
| `schedule_delay_s` | s | `arrival_s - planned_arrival_s`: positive = late; empty without a reference. Includes the initial delay of the bus. |
| `load_pax` | pax | As in `bus_trips.csv`: the same number during the whole trip. |

Example:

```
bus_id,line_id,line_type,stop_id,planned_arrival_s,arrival_s,departure_s,dwell_s,schedule_delay_s,load_pax
bus_M1.0,M1,metrobus,stop_WB_1,77.353,89.5,109.5,20.0,12.147,15
```

**Reference times on the Boavista network.** They come from the `until` times of the bus routes in `gabriel_sumo_osm/`, which SUMO took from a run with one bus per line and no cars. A delay of 60 s therefore means "60 s later than in that run", not "60 s behind the STCP timetable". Real traffic is slower than that run, so **some buses are late by construction, even without an initial delay**, and always at the same places: at low demand under S0 (seeds 1-5), 11 of the 64 line and stop pairs cause 77 % of the delays above 30 s (line `201:0` alone is typically 70-120 s late). To see the delay without the drawn part, subtract `initial_delay_s` (`bus_trips.csv`). Buses are not held at stops, so an early bus stays early (negative values). `python -m src.simulation.build_demand --network boavista` writes the times to `data/demand/boavista/timetable.csv`.

Columns are only ever added at the end, never renamed.

### `policy_log.csv`

One row each time a traffic-light controller's decision **changes**, not one per step. Under S0 the file has only its header.

| Column | Unit | Meaning |
|---|---|---|
| `time_s` | s | Time of the decision. |
| `group_id` | | Signal group: the lights of one intersection, which always switch together (for example `G17`). Defined in `config/signals/<network>.yaml`. |
| `event` | | `granted`: priority given as requested. `clipped`: early green given, but the conflicting green first had to reach its minimum. `denied`: refused. `ended`: the priority finished (bus passed, or phase over). `recovery`: the group was shifted back towards its original schedule after earlier priorities (no bus columns). |
| `bus_id`, `line_type` | | The bus concerned (empty for `recovery`). |
| `request_kind` | | `extend_green` (bus approach green but ending too early) or `early_green` (bus approach red: shorten the conflicting green). Empty for `ended` / `recovery`. |
| `schedule_delay_s` | s | Bus delay at its last checkpoint when the decision was taken. The first checkpoint is the entry into the network (initial delay plus insertion delay), the next ones are its stops. Empty if the bus has already left. |
| `load_pax` | pax | Bus load. |
| `eta_s` | s | Estimated time of the bus to the stop line. |
| `phase_index` | | Current phase of the group. |
| `remaining_before_s`, `remaining_after_s` | s | Remaining time of the current phase before and after the decision. |
| `extension_s` | s | `remaining_after_s - remaining_before_s`: green added (+) or removed (-). |
| `reason` | | For `clipped`: `min_green`. For `denied`: `rival` (S2: a bus that needs the opposite green scored higher, so nobody gets priority), `too_late` (the longest allowed extension would not get the bus through), `max_cross_red`, `min_green`, `lockout`, `busy` (another bus is being served), `transition` (yellow / all-red is running). For `ended`: `checked_out` or `phase_ended`. For `recovery`: the drift before the correction, e.g. `drift +5.0 s`. |
| `rival_id` | | S2 only: the bus it was compared with, the best one that needs another phase of the same group within the detection time. Empty without such a bus, and under S0 and S1. |
| `score`, `rival_score` | | Scores of `bus_id` and of the rival under the competition rule (`conditional.competition`): s x pax for `delay_x_load`, s for `delay_only`, minus the arrival time in s for `first_come`. |
| `competition` | | `won` or `lost`: outcome of the comparison. A bus that won can still be denied for another reason, for example `lockout`. |

To count comparisons, count the rows with a `rival_id`. The same pair can appear in several rows, because a row is written each time the decision changes. A comparison is logged only when the bus needs a signal change; if its green lasts long enough anyway, nothing is decided.

**Activations** = rows with `event` in `granted`, `clipped`. The same counts per group are in `run_meta.json` (`activations`).

Example:

```
time_s,group_id,event,bus_id,line_type,request_kind,schedule_delay_s,load_pax,eta_s,phase_index,remaining_before_s,remaining_after_s,extension_s,reason,rival_id,score,rival_score,competition
32.5,J1,granted,bus_L1.0,bus,extend_green,2.0,23,13.828,0,9.5,16.0,6.5,,,,,
46.5,J1,ended,bus_L1.0,bus,,2.0,23,,0,2.0,0.0,-2.0,checked_out,,,,
```

### `config_resolved.yaml`

All settings the run used, with every `--set` applied. The first sections have the layout of `config/scenarios.yaml`, so the file can be given to `--config`. `network` adds the network settings, the SUMO version and a short code (hash) for each network file; `run` adds policy, demand, seed and the codes of the demand files. A code changes when the content of its file changes.

### `run_meta.json`

Everything needed to reproduce or audit the run:

| Key | Meaning |
|---|---|
| `policy`, `demand`, `seed`, `network`, `label` | The run's identity. |
| `demand_level` | Definition of the demand level at the time of the run: its `car_scale` or its own `route_file`, and the distributions of the initial delay and the load (`null` = off). |
| `route_file` | Demand file used (identical across policies for the same demand and seed: paired comparison). |
| `step_length_s`, `end_s` | Simulation step and horizon (s). |
| `backend` | `traci` or `libsumo` (same results; libsumo is faster). |
| `controlled_groups` | Signal groups the Mesa layer may act on. |
| `signal_audit` | Safety check of `signals.xml`, made after the run and independent of the controller. Every value must be 0; otherwise the run ends with an error and must not be used. See below. |
| `detection`, `safety`, `conditional` | All policy parameters used. |
| `activations` | Granted priorities per group. |
| `final_drift_s` | How far each group is from its original schedule at the end (s, at most half a cycle). Close to 0 with cycle recovery, unless a priority was given shortly before the end. |
| `buses_unfinished` | Buses still in the network at the horizon (not in `bus_trips.csv`). |
| `sumo_command` | Exact SUMO command line. |
| `sumo_version`, `versions` | SUMO, Python, Mesa, TraCI and sumolib versions. Never mix results from different SUMO versions. |
| `git` | Commit hash and whether the working tree had uncommitted changes. |
| `started_utc`, `wall_time_s` | When the run started and how long it took (s). |

**Signal audit** (`signal_audit`):

| Key | Unit | Meaning |
|---|---|---|
| `main_side_green_s` | s | Time with main-street and side-street vehicle greens on together in one group. |
| `car_pedestrian_green_s` | s | Time with a pedestrian crossing green together with the vehicle phase that conflicts with it. |
| `short_pedestrian_greens` | | Pedestrian greens shorter than the minimum of that group. |
| `short_clearances` | | Yellow or all-red intervals shorter than programmed. |

---

## Measurement window

The network starts empty. Discard the warm-up period before computing KPIs. The Boavista demand runs 0-4500 s, with 0-900 s at reduced flow as warm-up (`warm_up_s` in `config/networks/boavista.yaml`). The 900 s are an assumption. Check them with pilot runs, for example with Welch's method on `summary.xml`. The output files contain the whole run; only `summary.csv` leaves the warm-up out. The toy runs 0-1800 s.

---

## `summary.csv` (several runs)

Written by `python -m src.simulation.summarise FOLDER`, one row per finished run below the folder.

| Column | Unit | Meaning |
|---|---|---|
| `network`, `label`, `policy`, `demand`, `seed` | | The run's identity. |
| `bus_trips`, `car_trips` | | Finished trips that started after the warm-up. |
| `bus_time_loss_s`, `car_time_loss_s` | s | Mean `timeLoss` of these trips (`tripinfo.xml`). It does not include the wait before entering the network (`departDelay`). |
| `bus_travel_time_s`, `car_travel_time_s` | s | Mean `duration` of these trips. |
| `priorities` | | Granted priorities, all groups, whole run. |
| `teleports` | | Teleports in the whole run. |
| `signals_safe` | | `True` if every value of `signal_audit` is 0. |
| `end_s`, `sumo_version`, `git_commit`, `git_dirty` | | Horizon and versions. `git_dirty` is `True` if the code had uncommitted changes. |
