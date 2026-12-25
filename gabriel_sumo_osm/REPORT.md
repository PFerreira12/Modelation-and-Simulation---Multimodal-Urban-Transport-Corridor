# Boavista extended corridor: decisions, evidence and answers

Built 2026-12-06/07 with SUMO 1.29.0 from `osm/08_map_with_sidewalks_restored.osm` (= `07_map_clean_even_more_simplified_and_longer.osm`
plus the footways restored from the original download).
This report records every modelling decision, the data or assumption behind it, and the evidence. Each
decision has an ID (N = network, S = signals, D = demand, B = buses) that the scripts refer to.
How to run the files is in `HOW_TO_RUN.md`.

## 0. Changes made after the first review (2026-12-07)

| Your observation | Cause | Fix |
|---|---|---|
| Car and pedestrian signal lines both green | The first build had no pedestrian crossings, so every green line on a crossing was a car signal, and the zebra and the stop line of the same road were switched together. | Sidewalks, walking areas and pedestrian crossing links are in the net. In 51 of the 142 signals a crossing link sits *inside* the signal program and is green only while the cars of the road it crosses are red (S-4, S-5). `tools/audit_signals.py` replays all 823 phases of both plans against SUMO's own conflict table: **0 pairs of conflicting links are green together**. Limit: see S-11. |
| Only two vehicle types, realistic size | The first version had car, taxi, motorcycle, van and truck. | Only `car` (4.5 m long, 1.8 m wide, 2.5 m gap) and `bus` (12 m, 2.55 m wide) remain (D-6). |
| Cars taking a loop instead of going straight | (1) U-turns through median crossovers (D-5). (2) The clean-up left 0.2 m long stubs of side streets (Rua de Ciríaco Cardoso, near net x ≈ 950 m) beside the avenue. A pure shortest-length router hopped through them, so cars jogged sideways out of the avenue and back. | U-turn routes are not generated (D-5). Every residential/service edge costs an extra 150 m while routes are computed (`RES_PENALTY` in `tools/make_routes.py`), so side streets are used only when a trip starts, ends or must cross there. All 260 peak and 204 off-peak routes were checked: **0 routes hop from the avenue through one residential/service edge and back**. |
| Sidewalks | I first restored sidewalks, then removed them when you asked for crosswalks only, then restored them again on your request (2026-12-07). | `osm/08_map_with_sidewalks_restored.osm` (167 footway ways restored by `scripts/restore_sidewalks_from_original.py`) and a net with sidewalks, walking areas and crossings (N-1, N-5). |
| Buses wait for customers in the road | The bus stops were generated with `--bus.parking`, so buses pulled out of the lane while dwelling. | Option removed (`tools/make_bus_lines.sh`). Buses now stop **in their lane** for the 20 s dwell time, blocking it (checked: 327 stop events, `parking="0"` in all). |

**Price of the sidewalks: capacity.** With wider junctions and crossing links, the network gridlocks at a lower
volume than without sidewalks. The shipped volume is therefore **0.40** of the data-derived value (D-2); without
sidewalks it was 0.50.

## 1. Headline

| | AM peak (08:00–09:00) | Off-peak (e.g. 10:00–11:00) |
|---|---|---|
| Config | `boavista.sumocfg` | `boavista_offpeak.sumocfg` |
| Car demand entering | 2,236 veh/h | 1,321 veh/h |
| Avenida da Boavista two-way flow at the calibration screenline | 749 veh/h (468 EB + 281 WB) | 407 veh/h |
| Buses | 156 buses/h, 21 STCP/UNIR lines | 117 buses/h |
| Signals | 142 signals in 22 groups, 90 s cycle; 51 have a pedestrian crossing link | same, 70 s cycle |
| Vehicle types | car, bus | car, bus |
| Teleports (seed 42) | 0 | 0 |
| Teleports (seeds 1, 2, 3) | 0, 0, 0 | — |
| Cars waiting outside at the end | 0 | 0 |
| Mean car time loss | 102 s | 87 s |
| Mean speed of corridor trips (> 2 km) | 25.5 km/h | 25.7 km/h |

The most important finding: **the volume derived from Câmara do Porto data (1,930 veh/h two-way) gridlocks
this SUMO network.** The shipped files use 40% of it, the highest tested level that runs without teleports or a growing queue
across four random seeds. At that level the corridor speed, 25 km/h, is close to TomTom's 2025 rush-hour
average for Porto (22 km/h). See D-2, Q4 and Q5.

## 2. Data sources found (Q1: reliability and age)

| # | Source | What it gave | Age of the data | Reliability for this model |
|---|---|---|---|---|
| [1] | Câmara do Porto, *Plano Municipal de Redução do Ruído 2.0* ([PDF](https://ambiente.cm-porto.pt/files/uploads/cms/ambiente/26/files/1643892010-n7CGNxp9jM.pdf)), Quadro 9, zone 04 "Boavista" | Avenida da Boavista, mean daytime hour, both directions: **1,100 veh/h, 1% heavy** ("2023" scenario, from recent CMP measurements). Older forecast: 1,600 veh/h, 8% heavy (2008 counts + 1.8%/yr) | Document published Feb 2022; counts probably 2019–2021 (year not stated) | **Medium.** Official municipal counts, but one number for the whole "Boavista" zone, a daytime average (not a peak), no direction split and no location. Pre-dates the Metrobus works, which cut the avenue to 2 general lanes per direction. |
| [2] | Metro do Porto, *Estudo de Procura – Linha Boavista* ([PDF](https://www.metrodoporto.pt/metrodoporto/uploads/document/file/627/relatorio_procura_boavista_imperio_anemona.pdf)) | AM peak hour is **08:00–08:59**; peak-hour → day factor for car traffic **9.5**; per-lane capacities "Avenida" **1,000**, "Rua normal" **750**, "Via rápida" **1,300** veh/h; model calibrated on ~540 counted links (R² 0.93) | Report April 2022; traffic data October 2019 | **Medium–high** for the factors (calibrated regional model), but it publishes no Boavista counts. |
| [3] | TomTom Traffic Index, Porto ([page](https://www.tomtom.com/traffic-index/city/porto)) | 2025: rush-hour mean speed **22 km/h**; mean congestion 46.9%; morning peak 75.4%, evening peak 111.9% | 2025 (published early 2026) | **Medium.** Large probe-data sample, but city-wide, not Boavista. Good for a plausibility check, not for calibrating one street. |
| [4] | Decreto-Lei 163/2006, Anexo, sec. 1.6.4 ([text](https://rdpc.uevora.pt/bitstream/10174/11734/6/Anexo%202_Decreto-Lei%20n.%c2%ba%20163_2006.pdf)) | Pedestrian green must allow crossing the carriageway, or up to the central refuge, **at 0.4 m/s** | Law in force since 2006 | **High** as the legal rule. Whether Porto applies it at every crossing is unknown (Bidarra [7] calls it "very penalising"). |
| [5] | Regulamento de Sinalização do Trânsito, DR 22-A/98, arts. 69, 71, 74 ([PDF](https://www.madeira.gov.pt//Portals/27/Documentos/Legislacao/1998_10_01_DecReg_22A_98_AprovaoRegulamentodeSinalizacaodoTransito_RST.pdf)) | Light sequence; **flashing green** = pedestrian red is imminent; **flashing amber** = pass with special care. No durations. | 1998, in force | High (rules), but no numbers. |
| [6] | Vilarinho et al. 2017, real plan of a Porto junction (project library, `Intelligent Traffic Lights Green Time Period Negotiaton.pdf`) | **3 s yellow + 2 s all-red**; **11 s** intergreen around the pedestrian stage; cycle ≈ 96 s; **8 s minimum green**; saturation flow **1,800** veh/h/lane straight | Paper 2017, plan probably c. 2012–2016 | **Medium–high**: a real Porto plan, but one junction, not on Boavista. |
| [7] | Bidarra 2019, MSc Coimbra ([PDF](https://estudogeral.sib.uc.pt/bitstream/10316/86500/1/AVALIA%c3%87%c3%83O%20DE%20ESTRAT%c3%89GIAS%20DE%20CONTROLO%20DOS%20ATRAVESSAMENTOS%20PEDONAIS%20EM%20SOLU%c3%87%c3%95ES%20SEMAFORIZADAS.pdf)) | Portuguese mid-block crossing: 114 s cycle, 14 s green + **3 s flashing green**; measured walking speed 1.22 m/s | 2019 | Medium (Coimbra, one site). |
| [8] | Gonçalves et al. 2023, Guimarães (project library) | Measured cycles 41–119 s; 3 s yellow + 3 s all-red | 2023 | Medium (another Portuguese city). |
| [9] | Viva Porto, 11 May 2026 ([article](https://viva-porto.pt/rua-boavista-porto-ciclovia-passeio/)) | Rua da Boavista (east of the Rotunda), peak max **750 veh/h** on two lanes | Counts from early 2026, by a private individual | **Low–medium**: recent, but unofficial and for a different street. Only used as an order-of-magnitude check. |
| [10] | Notícias ao Minuto, 25 Feb 2026 ([article](https://www.noticiasaominuto.com/pais/2944952/via-direita-da-avenida-da-boavista-sera-limitada-a-30-kmh)) | Right lane of Avenida da Boavista becomes shared with bikes/scooters, **30 km/h** | 2026 | High as news of a policy; not modelled (see N-4). |
| [11] | dados.gov.pt, *Sistema de Gestão de Tráfego – Semáforos* ([page](https://dados.gov.pt/en/datasets/sistema-de-gestao-de-trafego-semaforos)) | Locations of Porto's signals only; **no timing plans**; dataset marked archived | Updated May 2025 | Not usable for timings. |
| [12] | HCM 2010 lane-utilisation factors (via SUMO/FHWA practice) | Busiest lane carries 1.05× (2 lanes) / 1.10× (3 lanes) the average | Standard | Medium (US standard). |

**Not found online:** turning counts, origin–destination data, direction splits or signal timing plans for
Avenida da Boavista. Porto's signal plans exist in the Câmara's traffic centre (180 of its 300 systems
are centrally managed), but are not published. Some sites (IMT, Infraestruturas de Portugal, Diário da
República, repositorio-aberto.up.pt) could not be reached from this session. A GitHub project
(`zupanjulij/porto_junction`) that may contain a Porto junction model could not be read.

## 3. Network decisions

**N-1. Input and import options.** `boavista.osm` is `osm/08_map_with_sidewalks_restored.osm`: the map
`07_map_clean_even_more_simplified_and_longer.osm` plus restored footways (N-5). It covers Avenida da Boavista
from the Rotunda (Praça de Mouzinho de Albuquerque) to just west of Avenida do Marechal Gomes da Costa, about
3 km. The Metrobus busway is discarded, and no signals, roundabouts or bike lanes are guessed.
`--junctions.join` excludes the signal nodes (N-2). *Evidence:* your instruction of 2026-12-07.

**N-2. Median crossovers joined (a change from the previous version).** `--junctions.join` with a 15 m
radius, **excluding every OSM signal node**, so only the unsignalised nodes in the middle of each
dual-carriageway intersection are merged (12 joined junctions). *Evidence:* without it, vehicles crossing
the median waited on zero-length links and deadlocked. Even at 30% of the demand there were 11 teleports,
and at 100% there were 431, mostly at the Marechal Gomes da Costa junction. With the join, the same
demand gave 95, and the shipped level gives 0–1. Edge IDs did not change, and all 142 signals are kept.

**N-5. Sidewalks and crossings.**
- *OSM:* `scripts/restore_sidewalks_from_original.py` copies back from the original download
  (`01_original_map_ with_everything.osm`) every `highway=footway|pedestrian|steps` way whose nodes all lie
  within 30 m of a kept road: 167 ways (85 plain footways, 42 crossings, 9 `footway=sidewalk`, 21 pedestrian
  streets, 10 steps). The western extension (negative IDs) is not in the original download, so it has no
  restored footways, only its `sidewalk=*` tags.
- *Net:* `osmNetconvertPedestrians` typemap (sidewalk widths), `--osm.sidewalks` (tags and footways),
  `--sidewalks.guess` (the roads that still have none: the clean-up left `sidewalk=*` on only 47 of 174 roads),
  `--walkingareas` and `--crossings.guess`. Result: 126 pedestrian lanes, 447 walking areas, 158 crossings.
- *Cost:* wider junctions and crossing links reduce the capacity of the network (D-2).
- *Note:* an intermediate build with crosswalk ways only (no sidewalks) was stable up to ×0.50; it was dropped
  on your request.

**N-3. Default yellow 3 s and all-red 2 s** in netconvert's programs. These are overwritten by S-1 to S-9
anyway. *Evidence:* Porto plan [6].

**N-4. Not modelled:**
- The 30 km/h shared right lane of 2026 [10]. SUMO cannot give one lane its own speed limit through
  OSM tags here, and it would mostly affect bicycles, which are not simulated.
- The Metrobus and its signal priority. In reality, Metrobus priority shortens car greens at the crossings
  where it runs. The 49 signal nodes on the busway are dropped with it.
- Rua de São João de Brito as an *exit*. The built net has no turn into it (OSM turn rules), so it is
  used as an entry only.

## 4. Signal decisions

The OSM data places each signal on a single approach: a stop line or a zebra a few metres before or after a
junction. netconvert therefore builds 142 independent one-phase programs (green 85 s / yellow 3 s / red 2 s),
which know nothing of each other. This was the main unrealistic part of the previous versions.
`tools/make_signals.py` replaces them.

**S-1. Signals grouped into intersections.** Signals less than 45 m apart form one group, giving 22 groups.
Every signal in a group is cut from **one shared timeline**, so the main road and the side road are never
green together. *Evidence:* this is how a single controller works. 45 m captures the stop-line and zebra
signals of one dual-carriageway junction without merging neighbouring junctions (checked group by group;
table in `output/signal_plan_peak.txt`).

**S-2. Role of each signal.**
- *main*: an Avenida da Boavista approach, or a ring approach at the Rotunda.
- *side*: a cross-street approach, or an arm entering the Rotunda.
- *exit*: a signal just downstream of a junction, i.e. a crosswalk over an exit.

The role comes from the street name and from whether the nearest junction is downstream (approach) or
upstream (exit). Groups with no side approach are *crossings*: mid-block pedestrian lights (G03, G08,
G11, G13, G16, G18, G20).

**S-3. Phase sequence (intersections):** main green M → 3 s yellow → 2 s all-red → side green S → 3 s
yellow → 2 s all-red. Pedestrians crossing Avenida da Boavista walk during S; pedestrians crossing the
side street walk during M. *Evidence:* the 3 + 2 s intergreen is the Porto plan [6]; two-stage control is
standard in [6]–[8].

**S-4. Crossing links (new).** A crossing over a road is green **only while the cars of that road are red**:
crossings over Avenida da Boavista (or the Rotunda ring) walk during the side-street phase, crossings over
side streets during the main phase. Where a crossing link exists, cars that turn across it get `g` (green, yield), never a
protected `G`. *Evidence:* RST art. 69 and 74 [5] (a pedestrian green may not coincide with a conflicting car
green); verified by `tools/audit_signals.py` against SUMO's junction conflict table: 0 conflicting
`G`/`G` pairs in 823 phases per plan.

**S-4b. Pedestrian green time.** W = width of the carriageway crossed ÷ 0.4 m/s, rounded up. That gives
16 s for 2 lanes (6.4 m) and 25 s for 3 lanes (9.6 m). Pedestrians cross Avenida da Boavista one
carriageway at a time, to the central reserve. W includes 3 s of **flashing green** at the end [5], [7],
and 2 s of pedestrian clearance (red for everyone) follows. *Evidence:* DL 163/2006 [4] (law); flashing
green [5], [7]. The pedestrian time is a *minimum*: S is never shorter than W, and M never shorter than
the side-street W.

**S-5. Mid-block crossing sequence:** car green → 3 s yellow → 2 s all-red → pedestrian green W
(incl. 3 s flashing) → 2 s clearance → car green. Total car red = W + 4 s. *Evidence:* [4], [5], [6].
Pedestrians are not simulated, but cars see exactly the red they would see in reality.

**S-6. Exit signals** (a signal just downstream of a junction): green with the main phase. During the
side phase they show `g` when a crossing link is present (turning cars yield to walkers), otherwise `o`
(flashing amber, "pass with special care", RST art. 71 [5]). A solid red here would let a stopped car block the
junction box, which caused deadlocks in testing. Limitation: since no pedestrians are simulated, cars never
actually stop for the crossing.

**S-7. Green split (Webster).** Available green = C − 10 s, split between main and side in proportion to
the critical flow ratio q/s of each:
- q = busiest-lane flow from the routes, including the lane-utilisation factor [12];
- s = 1,800 veh/h/lane [6].

Each green is then raised to its pedestrian minimum (S-4) and to the 8 s minimum vehicle green [6].
*Evidence:* Webster's method, as in SUMO's `tlsCycleAdaptation.py` (previous thread). The resulting
degrees of saturation are listed per group in `output/signal_plan_peak.txt` (x = 0.03–0.37 at the
shipped demand). In most groups the pedestrian minimum, not the traffic, sets the side green.

**S-8. Cycle length: 90 s in the AM peak and 70 s off-peak, one common cycle for all groups.**
*Evidence:* the real Porto plan is ≈ 96 s [6]; Portuguese measured cycles range from 41 to 119 s
[7], [8]. A common cycle is needed for a green wave. 70 s is the shortest cycle that still fits a 25 s
pedestrian phase with a useful main green. Sensitivity in Q4: 80, 100 and 120 s.

**S-9. Offsets (green wave) for the AM peak direction (eastbound).** Each group's main green starts at
(distance from the west end) ÷ 11.1 m/s (40 km/h = 0.8 × the 50 km/h limit, as `tlsCoordinator.py`
assumes), modulo C. I checked with TraCI that SUMO starts the program at sim time = `offset`.
*Evidence:* Porto's central system coordinates main corridors (previous thread). The 40 km/h progression
speed is an **assumption**. Q4 shows that, as implemented, the green wave does not measurably help.

**S-11. Limit: 91 of the 142 signals have no crossing link.** SUMO can only build a crossing between two
sidewalks, and on a dual carriageway the median side has none. The mid-block pedestrian lights (G11, G13), the
Belos Ares / Guerra Junqueiro / Agramonte junctions (G12, G14, G15) and parts of the Rotunda therefore show
only car lines. In those the cars still stand red for the whole walk window (S-5), so the timing is right, but
there is no pedestrian line to look at. Fixing this needs a median sidewalk in the OSM data.

**S-10. Fixed-time, not actuated.** Porto's central system is adaptive [previous thread], but its logic is
not published. Fixed time with Webster splits is the standard stand-in, as in Turku. It is a source of
extra delay compared with reality (Q4).

## 5. Demand decisions

**D-1. Entries and exits.** All 21 open road ends where cars can enter and all 27 where they can leave
are used, from the 4-lane avenue ends to residential stubs (list in `tools/make_routes.py`, `FRINGE`).
*Evidence:* the network itself.

**D-2. Volume level.**
- Target from data: two-way flow on Avenida da Boavista at a screenline at net x = 1,500 m (between
  Rua da Argentina and Rua de O Primeiro de Janeiro), **1,930 veh/h** in the AM peak:
  1,100 veh/h mean daytime hour [1] × 13 h (07–20 h) ÷ 0.78 (share of daily traffic in 07–20 h, an
  **assumption**) ÷ 9.5 (peak → day factor [2]).
- Off-peak target: 1,100 veh/h, the daytime mean itself [1].
- **Shipped level: 0.40 × target** (749 veh/h at the screenline, 2,236 veh/h entering the network).

*Why not 1.0:* at 1.0 the model gridlocks (162 teleports, 2,514 cars unable to enter). 0.40 is the highest tested
level that was stable in four random seeds (0 teleports, nobody left waiting). At 0.45 one seed teleports 2 cars
at a Rotunda entry, at 0.5 there are 3 teleports and 78 cars cannot enter, and at 0.7 the Rotunda gridlocks
(112 teleports). Without sidewalks the stable level was 0.50.
Evidence that 0.40 is of the right order:
- (a) the corridor speed at 0.40 is 25 km/h, close to TomTom's Porto rush-hour speed of 22 km/h [3];
- (b) the screenline flow (≈ 750 veh/h two-way, ≈ 375 per direction) is in line with the 750 veh/h peak counted
  in 2026 on the two-lane Rua da Boavista next door [9], and with the avenue losing a lane per direction to the
  Metrobus after the counts in [1] were made.

The gap between 0.40 and 1.0 is the biggest uncertainty of the model. The true value can only be settled with
a count (Q2). SUMO's junction model, not the demand data, is what limits it.

**D-3. Where cars enter and leave (weights).** Each end gets a weight of lanes × per-lane capacity of its
road class [2] × a peak utilisation factor. The factors are 0.55 for the primary avenue, 0.45 for the
VCI ramps, 0.35 for secondary, 0.25 for tertiary and 0.08 for residential streets.
*Evidence:* the capacities are from [2]. The utilisation factors are an **assumption**, chosen so that the
avenue carries ~550 veh/h per lane before scaling (a typical peak load on an urban arterial) and a
residential stub ~60 veh/h.

**D-4. AM tidal split.** West end: production × 1.25, attraction × 0.75. Rotunda/east end: production ×
0.8, attraction × 1.2. The result is a 61/39 eastbound/westbound split at the screenline.
*Evidence:* an **assumption** that the AM peak runs towards the city centre and the Boavista business
district, consistent with the AM peak hour in [2]. There is no direction count online. The off-peak has
no tidal factor.

**D-5. Entry → exit probabilities.** A doubly-constrained gravity model (Furness balancing) over every
reachable pair, with these exclusions:
- the same street in and out;
- VCI ramp to VCI ramp;
- ends less than 150 m apart;
- routes more than 1.6 × the straight-line distance + 300 m (loops round the Rotunda);
- **routes that make a U-turn** (heading change > 135° between two consecutive edges), e.g. through the
  median crossover to reach a street on the opposite carriageway (new, see section 0).

There is no distance decay, because almost all trips begin and end outside this 3 km corridor. Routes
are the fastest paths at the speed limit. *Evidence:* the standard trip-distribution method when no OD
survey exists; **assumption** otherwise. The routes are in `boavista.rou.xml` and `boavista_offpeak.rou.xml`; the totals are in `output/make_routes_*.txt`.

Main entries at the shipped level:

| Entry | veh/h | Top destinations |
|---|---|---|
| Av. da Boavista, west end | 459 | VCI (west ramp) 41%, VCI (east ramp) 19%, Av. da Boavista east 8% |
| Av. da Boavista, east end (Rotunda side) | 294 | Av. da França 16%, Bom Sucesso 15%, Av. da Boavista west 14% |
| Av. Marechal Gomes da Costa | 262 | VCI 43% + 20%, Av. da Boavista east 8% |
| VCI ramps (each) | 195 | Av. da Boavista east 24%, França 10%, Bom Sucesso 9% |
| Rua de António Bessa Leite | 175 | Av. da Boavista east 25%, França 10%, Bom Sucesso 10% |

Exits: Av. da Boavista east 389, VCI west ramp 345, Av. da Boavista west 243, Bom Sucesso 185, França 185.

*Caveat:* the gravity model sends most west-end traffic to the VCI because the VCI ramps are big
attractors next to it. That is plausible for commuters from Foz/Matosinhos, but unverified.

**D-6. Vehicle types: only `car` and `bus`.**
- `car`: 4.5 m long, 1.8 m wide, minimum gap 2.5 m, acceleration 2.6 m/s², braking 4.5 m/s², max 50 km/h.
- `bus`: 12 m long, 2.55 m wide, minimum gap 3.0 m, acceleration 1.2 m/s², max 50 km/h.

*Evidence:* 4.5 m is the length of a European C-segment car and SUMO's standard passenger car; 12 m / 2.55 m is
the standard rigid urban bus (the STCP fleet on these lines). The 1% heavy-vehicle share of [1] is dropped,
since you asked for two types only. Since the edges of this network are 0.2–60 m long between junctions, these
are also the sizes at which vehicles still fit between signals.

**D-7. Time window and arrivals.** t = 0 is 07:45. 0–900 s is warm-up at 75% (excluded from results);
900–4500 s is 08:00–09:00 [2]. Cars arrive at random (`probability` flows), not in a burst. *Evidence:*
the previous version's `vehsPerHour` flows released one car per route at t = 0 and again at t = 900,
which with 300 routes is a 300-car burst.

## 6. Bus decisions

**B-1.** The bus routes are the OSM relations converted with `ptlines2flows.py`. `--min-stops 1` keeps
lines that touch the extended map at only one stop. The result is 38 flows on 21 lines (STCP 201–204,
208, 209, 302, 303, 402, 403, 501, 502, 504, 507, 508, 601, 803, 902, 903; UNIR 2046 and 9511), all of
which complete trips. Night lines and the Metrobus are left out. **Buses stop in their lane** (no `parking`) for a 20 s dwell, so they block the lane while "waiting for customers"; the dwell is the ptlines2flows default, an **assumption**. Headways are the **assumed** values of
the previous version (12–30 min peak; × 4/3 off-peak). I did not use STCP GTFS.

## 7. Validation run (shipped files)

`sumo -c boavista.sumocfg`, seed 42, SUMO 1.29.0:
- 2,843 vehicles inserted, none left waiting, **0 teleports**, 0 collisions, several emergency-braking warnings.
- Seeds 1, 2 and 3: 0 teleports; mean time loss 98–108 s; corridor speed 25.1–25.9 km/h.
- All 21 bus lines complete trips (38 flows, no U-turns on any route).
- Signal audit: `python3 tools/audit_signals.py tls_peak.add.xml` and `tls_offpeak.add.xml`: 823 phases each,
  **0 conflicting green pairs**.

Off-peak (`boavista_offpeak.sumocfg`): 1,734 vehicles, 0 teleports, time loss 87 s, 25.7 km/h.

## 8. Answers to your five questions

### Q1. How reliable are the data sources, and how old are they?
See the table in section 2. In short:
- **No source gives counts on this stretch at the peak hour.** The best volume data is the Câmara's
  noise-plan figure [1], a single daytime-average number for the whole Boavista zone, probably from
  2019–2021 and from before the Metrobus took a lane each way. It is official but coarse.
- The conversion factors [2] are solid but come from 2019 data.
- TomTom [3] is recent (2025) but city-wide.
- For signals, the law [4], [5] is certain, and the Porto/Portuguese timing practice [6]–[8] is
  real-world, but none of it is a Boavista plan. Every Boavista timing is therefore *modelled*, not
  *observed*.
- Everything about direction splits and origins/destinations is an assumption.

### Q2. How can I check the simulated traffic against real conditions?
In order of value for effort:
1. **Count at the screenline.** Film both carriageways at x ≈ 1,500 m (between Rua da Argentina and
   Rua de O Primeiro de Janeiro) on a weekday from 08:00 to 09:00, in 15-min bins, and count EB and WB.
   Add the Rotunda arms and the Gomes da Costa junction if you can. Compare with the edge counts using
   the GEH statistic, GEH = √(2(M−C)²/(M+C)); the usual target is GEH < 5 for 85% of counts (FHWA/UK
   DMRB practice). This one count settles the 0.40 vs 1.0 question (D-2).
2. **Travel times.** Use Google Maps' "typical traffic" or Directions with "depart at 08:30 on a
   weekday" for the Gomes da Costa → Rotunda trip, both directions, against corridor trip times from
   `output/tripinfo.xml` (median 362 s for trips > 2 km). Several runs of your own phone GPS work too.
3. **Signal timings.** Stopwatch or video 5+ cycles at G02 (Gomes da Costa), G10 (Bessa Leite),
   G15 (Agramonte) and one Rotunda arm. Record cycle, greens and pedestrian green, and the time each
   successive light on the avenue turns green (offsets). Put the measured values into
   `tools/make_signals.py` (the method from the earlier signal-timing research).
4. **Queues.** Note the maximum queue on the Rotunda approaches and on Gomes da Costa, and compare with
   sumo-gui.
5. **Bus running times.** Compare STCP's scheduled times between the Boavista stops (from its GTFS)
   with the simulated bus times.
6. **Ask the Câmara** (through your professor) for counts and plans. They exist in the traffic centre.

### Q3. Should volumes and signal timings change between peak and off-peak?
**Volumes: yes. Signals: probably, but the model only weakly supports it.**
- *Volumes:* off-peak is about 57% of the AM peak (1,100 vs 1,930 veh/h, from [1] and [2]), with no
  tidal imbalance. TomTom [3] says Porto's **evening** peak (112% congestion) is worse than the morning
  one (75%). A PM scenario would need higher volumes with the tide reversed (westbound), which I have
  not built.
- *Signals:* real controllers switch time-of-day plans, and Porto's system is adaptive. In the model,
  the off-peak plan (70 s) at off-peak demand gives 87 s time loss and 25.7 km/h. At the shipped peak
  volume the 70 s plan is as good as the 90 s plan (97 s vs 102 s time loss, 25.6 vs
  25.5 km/h, 0 teleports). Earlier, at a higher volume, the 70 s plan was clearly worse
  (153 s vs 137 s). So the longer peak cycle only pays off close to capacity. I kept 90 s for the peak because the real Porto plan is about 96 s [6].

### Q4. How sensitive are the results to the assumptions with no real data?
19 runs, from `tools/run_checks.py`, full lines in `output/sensitivity_runs.txt`. "×" is the share of the
data-derived volume (D-2); the shipped level is ×0.40.

| Run | Teleports | Cars still waiting to enter | Mean time loss | Corridor speed |
|---|---|---|---|---|
| **Shipped (×0.40, 90 s), seed 42** | 0 | 0 | 102 s | 25.5 km/h |
| Shipped, seeds 1 / 2 / 3 | 0 / 0 / 0 | 0 / 0 / 0 | 100 / 98 / 108 s | 25.6 / 25.9 / 25.1 |
| Volume ×0.3 | 0 | 0 | 93 s | 26.6 |
| Volume ×0.5 | 3 | 78 | 174 s | 18.9 |
| Volume ×0.55 | 0 | 38 | 182 s | 19.2 |
| Volume ×0.6 | 2 | 145 | 220 s | 16.8 |
| Volume ×0.7 | 112 | 868 | 278 s | 13.3 |
| **Volume ×1.0 (data value)** | **162** | **2,514** | 387 s | 11.1 |
| Cycle 80 s | 0 | 0 | 102 s | 25.4 |
| Cycle 100 s | 0 | 0 | 104 s | 25.0 |
| Cycle 120 s | 0 | 0 | 115 s | 24.8 |
| No green wave (offsets 0) | 0 | 0 | 104 s | 26.9 |
| Walking speed 1.2 m/s instead of 0.4 | 0 | 0 | 86 s | 28.2 |
| No AM tidal split | 0 | 0 | 107 s | 24.3 |
| Off-peak 70 s plan at peak demand | 0 | 0 | 97 s | 25.6 |

(×0.45, from separate runs: 2 teleports in seed 42, 0 in seeds 1–3, time loss 107–155 s.)

What this shows:
- **Total volume dominates everything, and the cliff is steep.** Up to ×0.40 the network is smooth. From
  ×0.45 a Rotunda entry can fail in some seeds, ×0.5 queues grow, and from ×0.7 the Rotunda gridlocks; at ×1.0
  the corridor is at 11 km/h. Treat the shipped level as "a busy AM peak", not as calibrated.
- **Cycle length** matters little up to 100 s; 120 s is 13% worse.
- **The green wave as implemented brings no benefit** (104 s without it, 102 s with it): within noise. Real
  offsets would have to be measured (Q2.3).
- **The pedestrian rule matters:** the legal 0.4 m/s walking speed costs about 16% of the time loss compared with a
  realistic 1.2 m/s (102 s vs 86 s), because the walk windows fix the side greens at the avenue junctions.
  Where you can measure the real pedestrian green, do.
- **The direction split matters little** (107 s without the tide, against 102 s with it).
- **Random seed noise** is about ±5% on time loss and ±1% on speed.

### Q5. Which intersections are likely to cause gridlock or teleports?
**The Rotunda is the first place to fail.** Teleports by location at rising volume: ×0.45: 2 ("wrong lane" at the short
Rotunda entry from the VCI/Bessa Leite, where cars for the ring queue behind cars for Rua de Júlio Dinis);
×0.5: 3 (Rotunda); ×0.7: 112, with Rua de Cinco de Outubro (19), the Rotunda (14 + 8), the avenue around x ≈ 2,400 m
(12), Rua de Júlio Dinis (8) and the ring's internal lanes (29); ×1.0: 162, with the Rotunda (27), Rua de Cinco de
Outubro (18), the avenue around x ≈ 2,400 m (15) and 2,200 m (10), and the avenue near x ≈ 400 m (9).
1. **The Rotunda ring (G17–G22), especially the entries from Rua de Cinco de Outubro, Rua de Júlio Dinis
   and the Avenida da Boavista east end.** The ring junction nodes fill up and the entries then wait for ever.
2. **Avenida da Boavista east of x ≈ 2,200 m and Rua de Cinco de Outubro** at ×0.7 and above: queues spill back from the Rotunda.
3. **G02 – Avenida do Marechal Gomes da Costa (west end)** and the **avenue near x ≈ 400 m** at ×1.0 only.
4. **G05–G07 – the VCI interchange**: most of the emergency braking, but no teleports.

At the shipped settings there are no teleports. Above ~0.45 of the data-derived volume, the Rotunda
gridlocks first.

## 9. What would most improve realism

1. A one-hour screenline count (Q2.1), to replace the 0.40 factor.
2. Measured signal plans at G02, G10, G15 and the Rotunda, put into `make_signals.py`.
3. The Rotunda's real priority rules and signal plan: the ring is where the model fails, and it is a priority
   roundabout in reality with lights on some arms.
4. A median sidewalk in the OSM data, so that the remaining 91 signals get pedestrian crossing links (S-11).
5. STCP GTFS headways.
