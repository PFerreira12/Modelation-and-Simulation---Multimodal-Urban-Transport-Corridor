# Output schema of one simulation run

Every run of `python -m src.simulation.run` writes one folder:

```
results/raw/<policy>_<demand>_<seed>/
```

for example `results/raw/bus_priority_peak_7/`. The policy is `fixed` (S0), `bus_priority` (S1) or `conditional` (S2). The demand is `normal` or `peak`.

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
| `run_meta.json` | Mesa | run | parameters, seed, versions: reproducibility |
| `detectors.add.xml` | Mesa | detector | detector definitions (input to SUMO, kept for traceability) |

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
| `id` | | Vehicle ID. Flow vehicles are `<flowID>.<n>`, so the flow name tells the origin-destination (for example `car_main_EB.12`, `BoavistaW_to_Franca_peak.3`). |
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

One `<interval>` per detector and 60 s interval. There is one detector per monitored approach lane, named `e2_<laneID>`, ending at the stop line. The list of approaches (and whether each is `main` corridor or `cross` street) is in `config/networks/<network>.yaml`.

**Queue definition (one for the whole project).** A queue is the number of vehicles in the jam on the detector. A vehicle is halting when it is slower than 5 km/h for at least 1 s, and belongs to the jam if it is at most 10 m behind the next halting vehicle. The thresholds are in `config/scenarios.yaml` (`queue:`).

| Attribute | Unit | Meaning |
|---|---|---|
| `id` | | Detector ID `e2_<laneID>`. |
| `begin`, `end` | s | Interval. |
| `maxJamLengthInVehicles` | veh | "The length of the longest jam recognized during the interval duration", in vehicles: **maximum queue** in the interval. Per interval it equals the maximum of the live readings the S2 policy uses (checked by `tests/integration/test_queues.py`). |
| `jamLengthInVehiclesSum` | veh | "The sum of all lengths of all jams recognized during the interval", in vehicles: basis for **cumulative queueing**. |
| `maxJamLengthInMeters`, `jamLengthInMetersSum` | m | The same in metres; "this includes the gaps between jammed vehicles". |
| `meanHaltingDuration` | s | "The mean halting duration of vehicles that entered the area and are still inside or have left the area within the reported interval." |
| `startedHalts` | | "The number of started halts" in the interval. |

Quotes are from the SUMO E2 documentation (checked 2026-11-10). For any other attribute (for example the `mean...` variants), read its definition on that page before using it. To get a **mean queue** over time without relying on an unverified attribute, a time-weighted queue series can be logged by Mesa on request.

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
| `planned_departure_s` | s | Scheduled insertion time: actual insertion minus insertion delay. |
| `entry_time_s` | s | Actual insertion time (= tripinfo `depart`). |
| `exit_time_s` | s | Time the bus left the network (= tripinfo `arrival`). |
| `travel_time_s` | s | `exit_time_s - entry_time_s` (= tripinfo `duration`). |
| `planned_travel_time_s` | s | Reference travel time of the line from the timetable; empty without a reference. |
| `total_delay_s` | s | `exit_time_s - (planned_departure_s + planned_travel_time_s)`: positive = late. Empty without a reference. **Reference deviation** for buses in absolute terms; divide by `planned_travel_time_s` for %. |
| `stops_served` | | Number of stops where the bus dwelt. |
| `load_pax` | pax | Passengers on board (constant per line type for now; empty if unknown). Use for passenger-weighted travel time. |

Example (toy corridor, S1, normal, seed 1):

```
bus_id,line_id,line_type,planned_departure_s,entry_time_s,exit_time_s,travel_time_s,planned_travel_time_s,total_delay_s,stops_served,load_pax
bus_L1.0,L1,bus,30.0,32.0,160.5,128.5,231.0,-100.5,2,40
```

### `bus_stops.csv`

One row per completed bus stop visit, in order of departure.

| Column | Unit | Meaning |
|---|---|---|
| `bus_id`, `line_id`, `line_type` | | As in `bus_trips.csv`. |
| `stop_id` | | SUMO bus stop ID. |
| `planned_arrival_s` | s | Reference arrival time at this stop; empty without a reference. |
| `arrival_s`, `departure_s` | s | Actual arrival at and departure from the stop. |
| `dwell_s` | s | `departure_s - arrival_s`. |
| `schedule_delay_s` | s | `arrival_s - planned_arrival_s`: positive = late; empty without a reference. |
| `load_pax` | pax | Load when leaving the stop; empty if unknown. |

Example:

```
bus_id,line_id,line_type,stop_id,planned_arrival_s,arrival_s,departure_s,dwell_s,schedule_delay_s,load_pax
bus_L1.0,L1,bus,stop_EB_1,79.75,58.0,78.0,20.0,-21.75,40
```

Passenger columns (boarded, alighted, waiting, left behind) will be added if the passenger/dwell model is built. Columns are only ever added at the end, never renamed.

### `policy_log.csv`

One row each time a traffic-light controller's decision **changes**, not one per step. Under S0 the file has only its header.

| Column | Unit | Meaning |
|---|---|---|
| `time_s` | s | Time of the decision. |
| `tls_id` | | Traffic light. |
| `event` | | `granted`: priority given as requested. `clipped`: given, but less than requested (a safety limit applied). `denied`: refused. `ended`: the priority finished (bus passed, or phase over). `recovery`: the light was shifted back towards its original schedule after earlier priorities (no bus columns). |
| `bus_id`, `line_type` | | The bus concerned (empty for `recovery`). |
| `request_kind` | | `extend_green` (bus approach green but ending too early) or `early_green` (bus approach red: shorten the conflicting green). Empty for `ended` / `recovery`. |
| `schedule_delay_s` | s | Bus delay at its last checkpoint when the decision was taken; empty if unknown (before the first stop, or no reference timetable). |
| `load_pax` | pax | Bus load. |
| `eta_s` | s | Estimated time of the bus to the stop line. |
| `phase_index` | | Current phase of the light. |
| `remaining_before_s`, `remaining_after_s` | s | Remaining time of the current phase before and after the decision. |
| `extension_s` | s | `remaining_after_s - remaining_before_s`: green added (+) or removed (-). |
| `reason` | | For `clipped` / `denied`: `max_extension`, `max_cross_red`, `min_green`, `lockout`, `busy` (another bus is being served), `transition` (yellow / all-red is running). For `ended`: `checked_out` or `phase_ended`. For `recovery`: the drift before the correction, e.g. `drift +5.0 s`. |

**Activations** = rows with `event` in `granted`, `clipped`. The same counts per light are in `run_meta.json` (`activations`).

Example:

```
time_s,tls_id,event,bus_id,line_type,request_kind,schedule_delay_s,load_pax,eta_s,phase_index,remaining_before_s,remaining_after_s,extension_s,reason
32.5,J1,granted,bus_L1.0,bus,extend_green,,40,13.828,0,9.5,15.828,6.328,
46.5,J1,ended,bus_L1.0,bus,,,40,,0,1.828,0.0,-1.828,checked_out
```

### `run_meta.json`

Everything needed to reproduce or audit the run:

| Key | Meaning |
|---|---|
| `policy`, `demand`, `seed`, `network` | The run's identity. |
| `route_file` | Demand file used (identical across policies for the same demand and seed: paired comparison). |
| `step_length_s`, `end_s` | Simulation step and horizon (s). |
| `controlled_tls` | Lights the Mesa layer may act on. |
| `detection`, `safety`, `conditional` | All policy parameters used. |
| `activations` | Granted priorities per light. |
| `final_drift_s` | How far each light ended from its original schedule (s); ~0 with cycle recovery. |
| `buses_unfinished` | Buses still in the network at the horizon (not in `bus_trips.csv`). |
| `sumo_command` | Exact SUMO command line. |
| `sumo_version`, `versions` | SUMO, Python, Mesa, TraCI and sumolib versions. |
| `git` | Commit hash and whether the working tree had uncommitted changes. |
| `started_utc`, `wall_time_s` | When the run started and how long it took (s). |

---

## Measurement window

The network starts empty. Discard the warm-up period before computing KPIs. The warm-up length is to be decided from pilot runs, for example with Welch's method on `summary.xml`. The toy runs 0-1800 s. Gabriel's current demand runs 0-4500 s, with 0-900 s at reduced flow as warm-up.
