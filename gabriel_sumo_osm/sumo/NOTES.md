# Boavista SUMO scenario: no Metrobus, no sidewalks

Built 2026-10-24 with SUMO 1.28.0. Open `boavista.sumocfg` in `sumo-gui` to run it.

This folder is `sumo/simplified_net_2026-10-24/` with two more things left out:
- **No Metrobus.** The busway (`highway=busway`, 8 OSM ways) is discarded on import by `boavista_overrides.typ.xml`. The M1 line, its routes and the Metrobus vehicle type are gone from the routes. The ordinary bus lanes on Avenida da Boavista (`bus:lanes`) are still there.
- **No sidewalks or walking areas.** The `osmNetconvertPedestrians` typemap is not loaded, so netconvert adds no sidewalk lanes. Nothing is guessed (`--sidewalks.guess`, `--crossings.guess` and `--walkingareas` were already off). The only lanes pedestrians may use are four that come from OSM ways themselves: one `highway=steps` way and three Largo de Ferreira Lapa service roads whose access tags allow walking.

The earlier versions are next to this folder: `sumo/simplified_net_2026-10-24/` and `sumo/archive_2026-10-20_with_guess_flags/`.

## Files

| File | What it is |
|---|---|
| `boavista.net.xml` | The network |
| `boavista.rou.xml` | Vehicle types, car flows and bus flows |
| `boavista.sumocfg` | Ties them together: 0–4500 s, step 0.5 s, seed 42, writes `output/` |
| `stops.add.xml` | 55 bus stops from the OSM platforms (needed by the bus routes) |
| `tls_actuated.add.xml` | Optional actuated versions of the 130 signal programs. **Not** loaded by the config (see Signals) |
| `lines.xml` | All 57 OSM bus lines, as netconvert exported them |
| `boavista.osm` | Copy of `osm/map_clean.osm`, the input |
| `build_net.sh` | Rebuilds the net, stops, lines and `tls_actuated.add.xml` |
| `boavista_overrides.typ.xml`, `boavista_fixes.con.xml` | Busway discard and the lane fixes, used by `build_net.sh` |
| `tools/make_routes.py` | Rebuilds `boavista.rou.xml`. **All demand assumptions are at the top of this file** |
| `tools/make_bus_lines.sh` | Rebuilds the raw bus routes in `tools/bus_ptlines_raw.rou.xml` from `lines.xml` |
| `output/` | Results of the validation run below |

Rebuild everything with:

```
export SUMO_HOME=/path/to/sumo; export PYTHONPATH=$SUMO_HOME/tools
cd sumo/no_metrobus_no_sidewalks_2026-10-24 && bash build_net.sh && bash tools/make_bus_lines.sh && python3 tools/make_routes.py 0.6 && sumo -c boavista.sumocfg
```

## Network

**Input.** `osm/map_clean.osm`. I checked it against `map_edited_2_relations_restored_with_ferreira_lapa.osm` minus its `action="delete"` objects, and the two are identical: 879 nodes, 207 ways and 139 relations, with the same tags, node lists and members.

**Command.** The tested command from `analysis/osm-tags-for-sumo.md` §5 **without** the 12 options you asked me to drop: `--junctions.join`, `--roundabouts.guess`, `--geometry.remove`, `--remove-edges.isolated`, `--remove-edges.by-type highway.track`, `--sidewalks.guess`, `--crossings.guess`, `--walkingareas`, `--bikelanes.guess`, `--tls.guess-signals`, `--tls.join` and `--tls.default-type static`. What is left:

```
netconvert --osm-files boavista.osm -o boavista.net.xml \
  --type-files osmNetconvert.typ.xml,osmNetconvertUrbanDe.typ.xml,boavista_overrides.typ.xml \
  --osm.turn-lanes --osm.lane-access --no-turnarounds.except-deadend \
  --ptstop-output stops.add.xml --ptline-output lines.xml \
  --output.street-names --output.original-names
```

A second pass, `netconvert -s boavista.net.xml -x boavista_fixes.con.xml --tls.rebuild`, applies two connection fixes.

**Result.** 420 edges, 130 signal programs, 55 bus stops and 57 bus lines. Every road is 50 km/h except cycleways, service roads, steps and the living street. The simplified net had 487 edges and 145 programs; the difference is the busway and the signals on it. Here is what dropping the guessing options changed, compared with the 2026-10-20 build:

- **Signals.** These now come only from OSM nodes tagged as signals: the 88 `highway=traffic_signals` nodes plus the signalised pedestrian crossings (`crossing=traffic_signals`), 166 nodes in all. Nothing is guessed or joined. Each signal node on a road becomes its own small program, including the pedestrian lights between junctions, which gives 130 programs instead of 55. Their timings are netconvert's defaults; static is netconvert's default type anyway.
- **Edges.** OSM geometry nodes are kept as edge splits, so there are 420 edges instead of 301. Close junctions and the dual-carriageway crossings stay as separate nodes.
- **The Rotunda** is imported as the OSM `junction=roundabout` ways, not as a guessed roundabout. Its priority still comes from the OSM roundabout tag.
- **No sidewalks, crossings, walking areas or guessed bike lanes.** This network is for vehicles only.
- **Nothing is removed.** Isolated bits and the 3 `highway=construction` ways are dropped by the typemap; the latter have `discard="true"`.

**Metrobus.** `boavista_overrides.typ.xml` sets `highway.busway` to `discard="true"`, so the busway is not imported. The OSM file is untouched.

**Fixes found while validating the routes** (in `boavista_fixes.con.xml`). The same OSM tagging faults show up as in the first build, under the same edge IDs as the simplified net, with lane indices one lower because there is no sidewalk lane:

1. **Rua do Campo Alegre eastbound was cut for cars** at edge `-1316240063`. Its only general lane had no onward connection, and only the bus lane continued. I added the missing lane connection.
2. **Avenida da Boavista where the Metrobus used to run.** On edges `1314938960` and `1314938961`, the right general lane was a dead end and the bus lane fed the general lane. I remapped them straight through.

The first build's third fix, which made two lanes before Casa da Música bus-only, isn't needed any more: without `--geometry.remove` and `--bikelanes.guess`, no car lane there leads only onto the busway.

**Still worth checking in netedit:**
- About nine lane drops remain where a car lane has no successor; these are turn-lane mismatches that netconvert warned about.
- Campo Alegre → Avenida da Boavista westbound has no direct path; the only route is round the Rotunda and back.
- Bus line 503 can't reach its Bom Sucesso / Ferreira Lapa terminal loop, because the `highway=construction` ways are discarded. Its route skips that stop.

## Signals

The config uses the **static programs in the net file**. With signals only where OSM tags them, the static programs carry more traffic with less delay than the actuated ones (see the table below), so `tls_actuated.add.xml` is **not** loaded any more. To try it, add it to `additional-files` in `boavista.sumocfg`.

All timings are netconvert defaults, not real ones. Retiming them in netedit (Part A item 7 of the analysis) is still the main step before calibrating.

## Demand: routes file

Method: the Guimarães approach [P4], with fixed entry→exit routes, each a `flow` in veh/h. Routes are the shortest paths in the built net (computed with sumolib), so each has a stable ID such as `BoavistaW_to_Franca`.

**Every number is an assumption. There are no counts yet.**

### Time

- The model is one weekday AM peak, 08:00–09:00.
- Simulation time 0 = 07:45.
- **0–900 s is warm-up** at 75% of peak flow. Exclude it from results.
- 900–4500 s is the peak hour.

### Demand level (`CAR_SCALE`)

The OD below is my estimate of a full peak: **5,761 car veh/h** entering, plus the buses. Results with seed 42 (waiting = vehicles still queued outside the network at the end):

| CAR_SCALE | Car veh/h | Waiting / teleports / mean time loss (static signals) |
|---|---|---|
| **0.6 (shipped)** | 3,455 | **0 / 0 / 36 s** |
| 0.7 | 4,032 | 66 / 1 / 96 s |
| 0.8 | 4,609 | 206 / 18 / 163 s |
| 1.0 | 5,761 | 2,332 / 271 / 282 s (gridlock) |

This is a big improvement on the first build, which was already congested at 0.4. The guessed and joined signal clusters were the bottleneck there.

`boavista.rou.xml` is generated at **0.6**, the highest level tested that runs with nothing queued and no teleports. Use `python3 tools/make_routes.py <scale>` to build your low, medium, peak and over-saturated levels; 0.7–0.8 is around capacity with the default signal timings.

### Entries and destination shares at CAR_SCALE 1.0

| Entry (boundary edge) | veh/h | Destinations |
|---|---|---|
| Av. da Boavista W (`1352740784#0`) | 1400 | Boavista E 35%, Av. da França 20%, Júlio Dinis 12%, Bom Sucesso 10%, Entre Campos 8%, Cap. H. Galvão 6%, N. S. Fátima 5%, Ten. Valadim 4% |
| Av. da Boavista E (`13854847#0`) | 900 | Boavista W 55%, Campo Alegre W 12%, França 10%, Bom Sucesso 10%, Júlio Dinis 8%, N. S. Fátima 5% |
| Rua do Campo Alegre W | 700 | Júlio Dinis 40%, Bom Sucesso 20%, Boavista E 15%, Entre Campos 10%, França 10%, Gólgota 5% |
| Rua de Cinco de Outubro | 600 | Boavista W 30%, Boavista E 30%, Júlio Dinis 15%, Bom Sucesso 15%, França 10% |
| Rua de Júlio Dinis | 500 | Boavista W 40%, França 25%, Boavista E 20%, Campo Alegre W 10%, N. S. Fátima 5% |
| Via Panorâmica (secondary) | 400 | Campo Alegre W 30%, Boavista W 25%, Boavista E / Júlio Dinis / França 15% each |
| Rua do Bom Sucesso | 300 | Boavista W 35%, Boavista E 25%, França 20%, Campo Alegre W 20% |
| Via Panorâmica (tertiary) | 150 | Campo Alegre W 50%, Bom Sucesso 50% |
| Rua de N. S. de Fátima | 150 | Boavista W 50%, Júlio Dinis 25%, Bom Sucesso 25% |
| Rua Capitão Henrique Galvão | 150 | Boavista W 40%, Boavista E 30%, Júlio Dinis 30% |
| Rua de Pedro Hispano | 150 | Boavista W 50%, Boavista E 50% |
| Rua de António Bessa Leite | 150 | Boavista E 70%, Boavista W 30% |
| Rua da Venezuela | 100 | Campo Alegre W 50%, Boavista E 50% |
| Rua de Agramonte (interior stub) | 80 | Boavista W 50%, Boavista E 50% |
| Travessa da Boa Viagem | 30 | Campo Alegre W 100% |

- **Main roads** are sized from their lane counts.
- **Side streets** get 30–150 veh/h each, the 50–150 band from the analysis.
- **Left out:**
  - the Largo de Ferreira Lapa stub, which is bus-only;
  - a second Agramonte stub, which only had 2.7 km detours;
  - Campo Alegre → Boavista W, which only goes round the Rotunda and back.

**Entries and exits found in the built net.** The script uses 15 entries and 15 exits. They match F6, with three differences:
- Rua de Entre Campos and Rua do Gólgota appear as separate exits.
- Two Rua de Agramonte stubs are open ends, because their onward residential streets were deleted in JOSM.
- One Rua Capitão Henrique Galvão exit is also an open end for the same reason.

### Rotunda turning splits at CAR_SCALE 1.0

These follow from the route shares above. Change the OD to change them.

| Arm entering the Rotunda | veh/h | Exits |
|---|---|---|
| Av. da Boavista (W side) | 1537 | Boavista E 56%, Av. da França 28%, Júlio Dinis 11%, N. S. Fátima 5% |
| Av. da Boavista (E side) | 900 | Boavista W 55%, Caldas Xavier 22%, França 10%, Júlio Dinis 8%, N. S. Fátima 5% |
| Rua de Júlio Dinis | 910 | Boavista W 45%, França 27%, Boavista E 26%, N. S. Fátima 3% |
| Rua de Cinco de Outubro | 600 | Boavista W 30%, Boavista E 30%, Júlio Dinis 15%, Caldas Xavier 15%, França 10% |
| Av. da França (from Cap. H. Galvão) | 150 | Boavista W 40%, Boavista E 30%, Júlio Dinis 30% |
| Rua de N. S. de Fátima | 151 | Boavista W 50%, Júlio Dinis 25%, Caldas Xavier 25% |

The Bom Sucesso traffic now leaves the Rotunda by Rua de Caldas Xavier instead of Júlio Dinis, because that is the shortest path in the new net.

### Vehicle mix (`vTypeDistribution id="mix"`)

| Type | Share |
|---|---|
| car | 78% |
| van (delivery) | 10% |
| motorcycle | 6% |
| taxi | 4% |
| truck | 2% |

- I used Guimarães [P4] as the reference, but its 17% taxis and 9% works vehicles look too high for Avenida da Boavista, so I folded them into cars and vans.
- Bicycles are not in the car flows.
- Buses have their own type (12 m, sigma 0.2).

### Buses (44 flows, about 184 buses/h across all lines and directions)

- **Source.** Routes come from the OSM bus relations via `ptlines2flows.py --use-osm-routes`, and stop at the OSM bus stops with `parking="true"`, so buses pull out of the lane at stops.
- **Included:**
  - the 22 daytime STCP lines that netconvert exported, in both directions where OSM has both: 200–204, 207–209, 302, 303, 402, 403, 501–504, 507, 601, 803, 902, 903 and 907;
  - UNIR 2046 and 9511.
- **Left out:**
  - the night lines 1M, 2M, 12M and 13M;
  - Flixbus 1783, which netconvert did not export anyway;
  - UNIR 9004 and 9018, and STCP 508, which ptlines2flows dropped because they had too few usable stops in the area.
- **Metrobus M1** is left out, along with the busway.
- **Line 503** loses its Bom Sucesso terminal loop (see the network checks above).
- **Headways are ASSUMED, not from GTFS.** The STCP open-data portal was not reachable from here.

| Headway | Lines |
|---|---|
| 12 min | 200, 201, 204, 207, 208, 501, 502 |
| 15 min | 202, 203, 209, 402, 403, 503, 504, 507, 601, 803, 902, 903, 907 |
| 20 min | 302, 303 |
| 30 min | 2046, 9511 |

Replace them with the median peak headways from STCP's GTFS, as Berlin did [P6], by editing `HEADWAY_MIN`.

## Validation run (shipped files)

`sumo -c boavista.sumocfg`, SUMO 1.28, seed 42, CAR_SCALE 0.6, static signals:
- 4,355 vehicles loaded and all 4,355 inserted; none left waiting.
- **0 teleports**, 0 collisions, 2 emergency-braking warnings.
- Mean trip 1.68 km at 10.8 m/s, mean time loss 36 s.
- All 24 bus lines completed trips.

It is still a baseline on assumed demand and default signal timings, not a calibrated model.
