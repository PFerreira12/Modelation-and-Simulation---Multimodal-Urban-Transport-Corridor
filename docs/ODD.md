# ODD description of the corridor model

The model simulates about 3 km of Avenida da Boavista in Porto and compares three traffic-signal policies. This page follows the ODD protocol (Overview, Design concepts, Details; [Grimm et al. 2020](https://jasss.soc.surrey.ac.uk/23/2/7.html)).

- **[A]** marks an assumption: a value or a rule that we chose without a source.
- Sections 1 to 7 are the seven ODD elements. Sections 8 to 10 add how the model was checked, its limitations and its results.

The model has two parts that run together:

| Part | Role |
|---|---|
| **SUMO** | The physical traffic. It moves every car and bus, forms the queues, stops the buses at their stops and runs the traffic lights. |
| **Mesa** (Python) | The decisions. It knows how late each bus is, chooses which bus asks for priority, and decides whether a green may be made longer or shorter. |

**What Mesa does not do.** It does not move vehicles. Cars, pedestrians and passengers are not Mesa agents. The agents do not learn and do not send messages to each other. With fixed signals (S0) Mesa only watches: the result is the same as with SUMO alone.

Versions: SUMO 1.28.0, Mesa 3.3.1, Python 3.11. How to run the model: [how_to_build_and_run.md](how_to_build_and_run.md).

## 1. Purpose and patterns

The model answers three questions:

1. Does bus priority reduce the delay of buses, and what does it cost the other traffic, above all on the side streets?
2. Does conditional priority keep most of the benefit with fewer interventions?
3. How do the answers change with demand?

| Policy | Rule |
|---|---|
| **S0** fixed | The signals follow their fixed plan. |
| **S1** bus priority | Every bus that approaches a signal asks for priority. |
| **S2** conditional priority | Only a late bus asks, and only if the queues that would have to wait are short. |

The model compares policies under equal conditions. It does not predict real travel times, because the traffic volumes and the signal plans are modelled, not measured.

We use these patterns to judge whether the model is good enough for that purpose:

- With S0, the coupled model gives exactly the same trips as SUMO alone.
- Under S0 at peak, traffic should flow without gridlock. Seeds with teleports (section 9): 0 of 10.
- Under S0 at peak, the speed on the corridor should be close to the average rush-hour speed in Porto, 22 km/h (TomTom 2025). The model gives 25.8 km/h (car trips longer than 2 km), somewhat faster. This is a plausibility check, not a calibration.

## 2. Entities, state variables and scales

There are two kinds of Mesa agents.

**Bus**: one agent per bus, from the moment it enters the network until it leaves.

| State variable | Meaning |
|---|---|
| line | Bus line and direction |
| initial delay (s) | How late the bus already was when it entered; drawn at random |
| passengers | Number of people on board, constant during the trip; drawn at random |
| schedule delay (s) | How late the bus is now, compared with its timetable |
| speed (m/s) | Read from SUMO |
| next signal | The next controlled intersection, the green the bus needs there and the distance to it; read from SUMO |

**Signal controller**: one agent per controlled intersection.

| State variable | Meaning |
|---|---|
| current phase, time left (s) | Read from SUMO |
| active priority | The bus being served, if any |
| last priority (s) | When the last priority started |
| last green (s) | When each road last had green |
| drift (s) | How far the signals are from their original schedule |

The **policy** (S0, S1 or S2) is not an agent. It is a rule that looks at the whole corridor and returns at most one request per intersection.

The **environment** is SUMO: roads, cars, signals and queue detectors. SUMO keeps the position, speed and lane of every car and bus. In this network one intersection has several traffic lights, which must switch together. We call them a *signal group* and always control the whole group.

| Scale | Value |
|---|---|
| Space | About 3 km of avenue, from the Rotunda da Boavista to just west of Avenida do Marechal Gomes da Costa, with its side streets |
| Signals | 142 lights in 22 groups. Mesa controls the 13 groups that buses cross: 7 intersections and 6 pedestrian crossings. The others keep their fixed plan. |
| Time step | 0.5 s, the same for SUMO and Mesa |
| Length of a run | 4,500 s. The first 900 s are warm-up and are left out of the results. |

## 3. Process overview and scheduling

Every step of 0.5 s, in this order:

1. **Observe.** Mesa reads from SUMO the buses, the signals and the queues.
2. **Update buses.** Buses that entered become agents. The delay of a bus is updated when it reaches a stop. Buses that left are removed.
3. **Take a snapshot.** The state is frozen, so all decisions of the step use the same information.
4. **Ask.** The policy returns its priority requests.
5. **Check.** Each controller accepts or refuses the request for its intersection, following the safety rules.
6. **Act.** Accepted changes go to SUMO, and SUMO simulates the next 0.5 s.

The order of the agents does not matter. The policy sees all buses at once, and each controller changes only its own signals.

## 4. Design concepts

- **Basic principles.** The priority actions are *green extension* and *early green*, the two most common ones in practice (TSP Handbook 2005, p. 53). The idea of S2, helping only late buses, is also used in practice.
- **Emergence.** Bus delays, queues and gridlock are not programmed. They result from the traffic in SUMO and the signal changes.
- **Adaptation.** Controllers change the length of a green. Drivers do not change their route.
- **Objectives.** No agent optimises anything. All decisions follow fixed rules.
- **Learning.** None.
- **Prediction.** The arrival time of a bus at a signal is estimated from its distance and current speed (7.2).
- **Sensing.** Mesa knows the exact position and speed of every bus **[A]**. Real detectors are less precise. Queues are only seen up to 150 m from the stop line.
- **Interaction.** A priority for one bus blocks the next priority at the same intersection for 90 s, so buses take opportunities from each other. In S2, two buses that need opposite greens also compete directly. Controllers influence each other only through the traffic they let pass.
- **Stochasticity.** Four things are random: when cars arrive, how drivers behave, the initial delay of each bus and its passengers. All of them depend on the seed and none on the policy. For the same seed, the three policies get the same vehicles, planned for the same times, so they are compared in pairs. Bus departures are the same for all seeds.
- **Collectives.** The lights of one signal group act as one.
- **Observation.** Each run records trips, queues, bus delays, every priority decision and every signal change ([output_schema.md](output_schema.md)). The main measure is *time loss*: the time lost by driving slower than the ideal speed. The time at bus stops and the time a vehicle waits to enter the network do not count.

## 5. Initialization

At time 0 the network is empty, all signals follow their fixed plan, and no priority is active. The traffic of the first 900 s fills the network at 75 % of the car demand. Runs differ only in the policy, the demand level and the seed.

## 6. Input data

| Input | Where it comes from |
|---|---|
| Road network | OpenStreetMap. Details: [REPORT.md](../gabriel_sumo_osm/REPORT.md), section 3 |
| Signal plans | One 90 s plan per signal group, calculated from traffic, Portuguese law and a real Porto example. They are not the real plans of the avenue. REPORT.md, section 4 |
| Car demand | Based on city traffic data, scaled to 40 % at peak, because the full volume blocks the simulated network. REPORT.md, section 5 |
| Bus lines | 21 lines, 156 buses per hour. Routes from OpenStreetMap; the frequency and the 20 s at each stop are **[A]**. REPORT.md, section 6 |
| Bus timetable | Synthetic: the times of a SUMO run with one bus per line and no cars. It is not the STCP timetable. |

There are three demand levels:

| Level | Car demand | Initial delay of buses, mean **[A]** | Passengers per bus, mean |
|---|---|---|---|
| low | 0.24 **[A]** | none | 7 **[A]** |
| normal | 0.32 **[A]** | 15 s | 13 (STCP 2024) |
| peak | 0.40 | 45 s | 26 **[A]** |

Car demand 1 is the full volume from city data. Delays and passengers follow a normal distribution cut at a minimum and a maximum; all values are in [scenarios.yaml](../config/scenarios.yaml).

What this means for the results:

- All levels are the same morning traffic, scaled. They are not different times of the day.
- The bus frequency is the same at all levels.
- Initial delay and passengers change together with the cars. A difference between two levels is therefore not caused by the cars alone.
- The bus routes contained waiting times that held early buses at stops. We removed them, because they hide the time that priority saves. S0 therefore differs from the numbers in REPORT.md.
- The proposal included the MetroBus. It is not simulated, because its lane is not part of this network.

## 7. Submodels

The values are the defaults in [scenarios.yaml](../config/scenarios.yaml). They are listed in 7.8.

### 7.1 Bus delay

When a bus enters, its delay is the initial delay plus the time it had to wait to enter. At each stop, the delay becomes the arrival time minus the planned arrival time. The initial delay only moves the timetable of the bus. It never changes how the bus drives.

### 7.2 Arrival at a signal

`arrival time = distance to the stop line / speed`, with a speed of at least 1 m/s **[A]**.

A bus asks for priority when it is less than 20 s away **[A]**. It does not ask while it still has a stop before the signal **[A]**, because it would stop there and waste the green. The estimate ignores the vehicles in front of the bus.

The bus needs its green until it has passed the last light of the intersection that this green serves, plus a margin of 2 s **[A]**.

### 7.3 Who asks

- **S0:** nobody.
- **S1:** every bus. If several buses approach the same intersection, the first to arrive asks.
- **S2:** a bus may ask only if
  1. it is more than 30 s late, and
  2. on every road that would have to wait, the queue on the busiest lane is shorter than 8 vehicles.

  A third condition, a minimum number of passengers, exists but is switched off. At a pedestrian crossing no vehicles have to wait, so there is no queue to check.

  If another bus needs the opposite green, the bus with the longer delay wins **[A]**. If both are equally late, the first to arrive wins. If the winner does not meet the conditions, nobody gets priority.

### 7.4 What the controller does

- **Green extension:** the bus has green, but not for long enough. The green gets longer, by at most 10 s. If that is not enough for the bus to pass, nothing changes **[A]**.
- **Early green:** the bus has red. The green that is on, for the other road or for pedestrians, ends earlier. If it already has its shortest length, nothing changes.

When the bus has passed, extra green that was not used is given back. While one bus is being served, the intersection refuses all others.

### 7.5 Safety rules

The controller applies them whatever the policy asks. The limits in seconds are settings with an accepted range. The first two rules and the pedestrian minimum are fixed.

- All lights of an intersection change together.
- Only the length of a green changes. Yellow and all-red always run in full, and no phase is skipped.
- A green is never cut below 8 s for vehicles, or below the time that pedestrians need to cross at 0.4 m/s (Portuguese law, DL 163/2006).
- An extension may not keep the other road red for more than 90 s **[A]**.
- The same intersection starts at most one priority every 90 s.

After every run, a separate check reads SUMO's own record of the signals and looks for conflicting or too short greens. A run with any violation ends with an error.

### 7.6 Return to the schedule

A longer or shorter green shifts the signals of that intersection against their neighbours. In the next greens, the controller makes up for the shift, within the same safety rules **[A]**.

### 7.7 Queues

The queue on a lane is the number of vehicles standing on its detector: slower than 5 km/h for at least 1 s, and at most 10 m behind the next one (SUMO's default definition). A road with several lanes counts with its busiest lane. Detectors go from the stop line up to 150 m back, or to the previous intersection. If a detector is too short for 8 vehicles, a full detector counts as a long queue.

### 7.8 Parameters

| Setting | Value | Unit | Origin |
|---|---|---|---|
| `detection.detection_eta_s` | 20 | s | **[A]**; Vancouver uses 15 s (TSP Handbook, p. 146) |
| `detection.v_min_mps` | 1 | m/s | **[A]** |
| `detection.clearance_margin_s` | 2 | s | **[A]** extra green so that the bus clears the stop line |
| `safety.min_green_s` | 8 | s | Real plan of a junction in Porto (Vilarinho et al. 2017, in REPORT.md) |
| `safety.max_extension_s` | 10 | s | AC Transit, Oakland (TSP Handbook, p. 101) |
| `safety.max_cross_red_s` | 90 | s | **[A]** one signal cycle |
| `safety.lockout_s` | 90 | s | One cycle; recovery takes one or two cycles (TSP Handbook, p. 22) |
| `safety.cycle_recovery` | true | | **[A]** own rule (7.6) |
| `conditional.use_delay` | true | | Project proposal |
| `conditional.delay_threshold_s` | 30 | s | TriMet, Portland (TSP Handbook, p. 159) |
| `conditional.use_queue` | true | | Project proposal |
| `conditional.queue_threshold_veh` | 8 | veh | Derived: what one lane lets pass in the shortest side green (16 s at 1,800 vehicles per hour) |
| `conditional.use_load` | false | | Optional condition |
| `conditional.load_threshold_pax` | 13 | pax | Mean load of STCP buses in 2024 |
| `conditional.competition` | delay_only | | **[A]** own rule; it does not depend on the assumed passengers |

## 8. How the model was checked

Automated tests in `tests/` check the points below. The second and third run on a small artificial network, the others on the Boavista network.

- S0 with Mesa gives the same trips as SUMO alone;
- the same settings and seed give the same results twice;
- S2 without its conditions, and with the first bus to arrive winning, gives the same results as S1;
- the signals stay safe on the real network, even with the least strict settings that are accepted;
- the lights and detectors in the configuration match the network.

## 9. Limitations

- Traffic volumes and signal plans are modelled, not measured. The largest uncertainty is the car volume: only 40 % of the volume from city data fits the simulated network (REPORT.md, section 5).
- Buses are late against a synthetic timetable. Some lines are always late at the same stops, even without an initial delay.
- How often S2 acts at peak depends mostly on the assumed initial delay. We therefore report S2 with and without it.
- Buses always stop for 20 s. Passengers do not change the time at stops.
- Pedestrians are not simulated. Their green time is kept, whether somebody crosses or not.
- An early green can do little for buses on the avenue. At several intersections the side street already has the shortest green that pedestrians allow. It works mainly at the Rotunda.
- The queue condition of S2 matters almost only at one intersection (G17), because the queues that would have to wait at the others stay short at these demand levels.
- SUMO removes a vehicle that is stuck for 300 s and puts it back further ahead (a *teleport*). We count teleports and report them. One known cause is two buses side by side at the Rotunda, each needing the lane of the other. The only teleport of the final check was a bus in the wrong lane at that place.

## 10. Findings

Final check: 3 policies, 3 demand levels and 10 paired seeds, plus S2 without initial delay (120 runs). Trips that start in the warm-up are left out. The values are means over the seeds, with 95 % intervals. No run had a signal conflict.

| Time per trip (s) | low | normal | peak |
|---|---|---|---|
| Buses, time lost under S0 | 63.2 | 69.5 | 76.6 |
| Buses, saved by S1 | 12.2 ± 1.6 | 14.1 ± 1.4 | 14.8 ± 2.1 |
| Buses, saved by S2 | 1.5 ± 1.1 | 4.6 ± 1.8 | 10.6 ± 2.4 |
| Buses, saved by S2 without initial delay | same as S2 | 3.8 ± 1.3 | 3.4 ± 2.1 |
| Cars, time lost under S0 | 86.0 | 94.0 | 100.1 |
| Cars, saved by S1 | 7.2 ± 1.0 | 6.4 ± 1.0 | 6.2 ± 1.3 |
| Cars, saved by S2 | 0.4 ± 0.2 | 1.1 ± 0.7 | 3.0 ± 0.8 |
| Cars, saved by S2 without initial delay | same as S2 | 0.8 ± 0.5 | 0.7 ± 1.1 |

| Per run | low | normal | peak |
|---|---|---|---|
| Priorities, S1 | 185 | 188 | 186 |
| Priorities, S2 | 19 | 44 | 128 |
| Priorities, S2 without initial delay | same as S2 | 18 | 20 |
| Seeds with teleports, S0 / S1 / S2 | 0 / 0 / 1 | 0 / 0 / 0 | 0 / 0 / 0 |

- **S1 against S2.** S1 is better for buses and for cars at all three levels. At peak the difference is 4.2 ± 1.8 s for buses and 3.1 ± 1.2 s for cars. S2 was not adjusted to change this.
- **Why S2 comes closer at peak.** More buses start late there. Without initial delay, S1 is 11.4 ± 3.2 s better for buses at peak, about the same as at low demand (10.7 ± 1.5 s). Higher demand was not tested.
- **Fewer interventions.** For buses, S2 gives about the same benefit per priority as S1; it just gives fewer. At peak it gives 68 % of the priorities of S1 and gets 71 % of its bus saving; at normal demand 24 % and 33 %, and at low demand 10 % and 12 %. For cars it gets less per priority: at peak 49 % of the car saving of S1.
- **Competition between two buses (S2).** Two buses needed opposite greens and one of them got priority 1.2 times per run at low, 4.2 at normal and 9.6 at peak demand; both were late enough to ask only 0, 0 and 2.9 times.
- **Not every bus gains.** Under S1, for every 10 buses that get faster, 3.7 get slower at low, 4.0 at normal and 4.5 at peak demand.
- **Side streets.** We compared the whole trip of the cars that enter from each street. Under S1, cars from most streets save time. Cars from Rua de Agramonte clearly lose time under S1 at low (4.4 ± 1.6 s) and normal demand (5.2 ± 2.0 s), in all 10 seeds. Under S2 they lose at normal (2.3 ± 2.3 s) and peak demand (3.6 ± 2.6 s), and cars from Rua de Nossa Senhora de Fátima lose at low demand (2.1 ± 2.0 s). We compared about 20 streets at 3 levels, so one or two small losses per policy can be chance.
- **One corrected signal.** A light at the exit from the Rotunda to Rua de Nossa Senhora de Fátima was timed as a side street, and we corrected it. Its pedestrian crossings now stop the cars that enter from that street. All runs of the final check use the corrected signal. A separate test compared both versions (S0, peak, seeds 1-3): the time lost by cars entering from that street went up from 102 to 115 s per trip, and the time lost by cars leaving by it went down from 186 to 104 s. One of the three runs before the correction had 2 teleports.

## References

- Grimm, V. et al. (2020). The ODD Protocol for Describing Agent-Based and Other Simulation Models: A Second Update to Improve Clarity, Replication, and Structural Realism. *Journal of Artificial Societies and Social Simulation* 23(2), 7. <https://doi.org/10.18564/jasss.4259>
- Smith, H. R., Hemily, B. and Ivanovic, M. (2005). *Transit Signal Priority (TSP): A Planning and Implementation Handbook*. US Department of Transportation. [PDF](https://nacto.org/wp-content/uploads/transit_signal_priority_handbook_smith.pdf). Page numbers are the printed ones.
- STCP (2024). *Relatório e Contas 2024*, p. 22: mean load and capacity of the buses.
- Sources of the network, the signals and the car demand: [REPORT.md](../gabriel_sumo_osm/REPORT.md), section 2.
