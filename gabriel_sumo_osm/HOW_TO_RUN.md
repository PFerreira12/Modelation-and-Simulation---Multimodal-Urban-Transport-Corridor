# How to run the extended Boavista simulation

You only need SUMO (built with 1.29.0; 1.28 should work). Nothing has to be rebuilt.

1. Keep the whole `extended_map_2026-12-06/` folder together.
2. Open **sumo-gui**, then **File → Open Simulation…**:
   - `boavista.sumocfg`: weekday **AM peak**. t = 0 is 07:45; 0–900 s is warm-up; 900–4500 s is 08:00–09:00.
   - `boavista_offpeak.sumocfg`: an **off-peak** hour, same layout.
3. Set **Delay** to 50–100 ms and press **▶ Run**.

Without the window: `sumo -c boavista.sumocfg`. Results go to `output/`.

`REPORT.md` explains every decision, the data behind it, and answers your five questions.

## Files

| File | What it is |
|---|---|
| `boavista.sumocfg`, `boavista_offpeak.sumocfg` | The two scenarios |
| `boavista.net.xml` | Network from `boavista.osm` (= `osm/08_map_with_sidewalks_restored.osm`), with sidewalks, walking areas and pedestrian crossings |
| `boavista.rou.xml`, `boavista_offpeak.rou.xml` | Vehicle types, car flows on fixed entry→exit routes, bus flows |
| `tls_peak.add.xml`, `tls_offpeak.add.xml` | The signal plans (90 s and 70 s cycles). They replace netconvert's defaults when loaded |
| `stops.add.xml`, `lines.xml` | Bus stops and the OSM bus lines |
| `build_net.sh`, `boavista_overrides.typ.xml` | Rebuild the network |
| `tools/make_routes.py` | The demand model. All volume and OD assumptions are at the top |
| `tools/make_signals.py` | The signal-plan generator. All timing rules are at the top |
| `tools/audit_signals.py` | Checks that no two conflicting signal links (car/car or car/pedestrian) are green together |
| `tools/make_bus_lines.sh` | Raw bus routes from `lines.xml` |
| `tools/run_checks.py` | The 19 validation and sensitivity runs of REPORT.md Q4 |
| `output/` | Results of the shipped runs, the signal tables (`signal_plan_*.txt`), the OD matrices (`od_*.csv`) and the sensitivity results |

## Changing things

Run these inside the folder, with `SUMO_HOME` set and `PYTHONPATH=$SUMO_HOME/tools`:

```
python3 tools/make_routes.py --scale 0.5               # other demand level (default 0.40; 1.0 = Câmara data value, gridlocks)
python3 tools/make_routes.py --period offpeak
python3 tools/make_signals.py                          # re-time signals for the current boavista.rou.xml
python3 tools/make_signals.py --period offpeak
python3 tools/make_signals.py --cycle 100              # other cycle length
python3 tools/audit_signals.py tls_peak.add.xml        # signal conflict check (expect 0)
```

Re-run `make_signals.py` after changing the routes, because the green splits follow the demand.

To rebuild everything from the OSM file:

```
bash build_net.sh && bash tools/make_bus_lines.sh
python3 tools/make_routes.py && python3 tools/make_routes.py --period offpeak
python3 tools/make_signals.py && python3 tools/make_signals.py --period offpeak
sumo -c boavista.sumocfg
```

To rebuild the OSM file from the cleaned map plus the footways of the original download:
`python3 scripts/restore_sidewalks_from_original.py "osm/01_original_map_ with_everything.osm" osm/07_map_clean_even_more_simplified_and_longer.osm osm/08_map_with_sidewalks_restored.osm 30`

If the OSM file changes, the edge IDs in `FRINGE` (make_routes.py) may need updating.

## Reading the signals in sumo-gui

Right-click a traffic light → *Show phases*. A mid-block crossing shows, for cars, green → 3 s yellow →
red for 2 s + the pedestrian green + 2 s. At junctions, the Avenida da Boavista lights and the side-street
lights of the same group alternate. A pedestrian crossing line is green only while the cars it crosses are red.
51 of the 142 signals have a crossing line (see REPORT.md S-11 for the others). Exit signals show `g`/flashing amber
while pedestrians would cross.

Only two vehicle types are used: `car` (4.5 m) and `bus` (12 m). Pedestrians are not simulated.
