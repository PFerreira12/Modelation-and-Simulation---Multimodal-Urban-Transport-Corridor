# How to run the Boavista simulation, and what each file is

## The short version

You only need SUMO installed. Nothing has to be rebuilt.

1. Download the whole `no_metrobus_no_sidewalks_2026-10-24/` folder and keep the files together, because they refer to each other by name.
2. Open **sumo-gui**: the "SUMO GUI" entry in the Start menu on Windows, or `sumo-gui` in a terminal.
3. Go to **File → Open Simulation…** and pick `boavista.sumocfg`.
4. Set the **Delay** box in the toolbar to something like 50–100 ms so you can watch the traffic, then press the green **▶ Run** button.
5. The simulation runs from 0 to 4500 s (07:45–09:00). Ignore the first 900 s, which are warm-up; the peak hour is 900–4500 s.

To run it without the window, which is faster, open a terminal in the folder and type:

```
sumo -c boavista.sumocfg
```

At the end it prints a summary: vehicles inserted, teleports, average speed and time loss. The detailed results go to the `output/` folder.

## What each file is

### The three files SUMO actually runs

| File | What it is |
|---|---|
| `boavista.sumocfg` | **The file you open.** A short settings file that tells SUMO which network, routes and extra files to load. It also sets the time window (0–4500 s), the step size (0.5 s), the random seed (42), and where to write results. |
| `boavista.net.xml` | **The road network.** Every road (*edge*), lane, junction, allowed turn (*connection*), speed limit and traffic-light program. netconvert made it from the OSM map. Open it in **netedit** to look at it or change it. |
| `boavista.rou.xml` | **The traffic.** Three parts: vehicle types (car, van, motorcycle, taxi, truck, bus), the 56 fixed car routes from one edge of the map to another, and *flows* that say how many vehicles per hour use each route. The bus lines are here too, with their routes, stops and headways. |

### Files loaded alongside the network

| File | What it is |
|---|---|
| `stops.add.xml` | The 55 bus stops, taken from the OSM bus-stop platforms. The bus routes refer to these stops, so the config loads this file. |
| `tls_actuated.add.xml` | **Optional, and not loaded.** Alternative "actuated" versions of the 130 traffic-light programs, where green extends while cars keep arriving. To try them, add the file to `additional-files` in the `.sumocfg`, separated by a comma: `stops.add.xml,tls_actuated.add.xml`. |

### Results (`output/`)

| File | What it is |
|---|---|
| `output/tripinfo.xml` | One line per finished trip: departure and arrival time, route length, waiting time, time loss. This is the main file for analysis. |
| `output/summary.xml` | One line per time step: how many vehicles are running, waiting to enter, arrived, mean speed. Good for plotting congestion over time. |
| `output/warnings.log` | SUMO's warnings from the last terminal run (teleports, emergency braking). |

The files already in `output/` are from my test run. A new run overwrites them.

### Files used to build the network (only needed to rebuild it)

| File | What it is |
|---|---|
| `boavista.osm` | The input map, a copy of `osm/map_clean.osm` |
| `build_net.sh` | The script that runs **netconvert** to turn `boavista.osm` into `boavista.net.xml`, `stops.add.xml`, `lines.xml` and `tls_actuated.add.xml` |
| `boavista_overrides.typ.xml` | A small *type map*. It tells netconvert to discard `highway=busway`, so the Metrobus is left out. SUMO's own type maps, which ship with SUMO, set the speeds and lane rules for every other road type |
| `boavista_fixes.con.xml` | Two hand fixes to lane connections that the OSM tags got wrong: one on Rua do Campo Alegre, and one on two Avenida da Boavista edges. `build_net.sh` applies them in a second pass |
| `lines.xml` | All 57 bus lines found in the OSM file, as netconvert exported them. This is the raw input for the bus routes |

### Files used to build the traffic (`tools/`)

| File | What it is |
|---|---|
| `tools/make_routes.py` | **The demand model.** It writes `boavista.rou.xml`. Every assumption sits at the top of the file: entry volumes and destination shares (`OD`), the vehicle mix (`VTYPES`), and bus headways (`HEADWAY_MIN`). Edit those and re-run it to change the traffic |
| `tools/make_bus_lines.sh` | Removes the night lines and Flixbus from `lines.xml`, then runs SUMO's `ptlines2flows.py` to turn the remaining bus lines into routes |
| `tools/lines_daytime.xml` | `lines.xml` with the night lines removed (made by the script above) |
| `tools/bus_ptlines_raw.rou.xml` | The raw bus routes from `ptlines2flows.py`. `make_routes.py` reads them and sets each line's headway |

### Documentation

| File | What it is |
|---|---|
| `NOTES.md` | The technical notes: how the network was built, the fixes, every demand assumption, the Rotunda turning splits, and the test results |
| `HOW_TO_RUN.md` | This file |

## Changing the amount of traffic

The routes file is made at **60%** of my estimated peak (`CAR_SCALE` 0.6), the highest level that runs without jams on the current signal timings. To make another level:

```
python3 tools/make_routes.py 0.8
```

Run that inside the folder. It overwrites `boavista.rou.xml`. Then run the simulation again. Useful levels are 0.4 (light), 0.6 (shipped), 0.7–0.8 (at capacity) and 1.0 (over-saturated, gridlocks).

This step needs Python 3 and SUMO's Python tools on the path. Set `SUMO_HOME` to your SUMO install folder, then:
- Windows: `set PYTHONPATH=%SUMO_HOME%\tools`
- macOS/Linux: `export PYTHONPATH=$SUMO_HOME/tools`

## Rebuilding everything from the OSM file

You only need this if you change `boavista.osm` or the fixes. Run it from inside the folder, in a bash shell (on Windows: Git Bash or WSL):

```
export SUMO_HOME=/path/to/sumo
export PYTHONPATH=$SUMO_HOME/tools
bash build_net.sh                 # network, bus stops, bus lines, actuated signals
bash tools/make_bus_lines.sh      # raw bus routes
python3 tools/make_routes.py 0.6  # routes file
sumo -c boavista.sumocfg          # run
```

**Edge IDs change if the OSM file changes.** If they do, `make_routes.py` (the `IN` and `OUT_E` lists) and `boavista_fixes.con.xml` need their IDs updated.

## Tips in sumo-gui

- **Right-click** a vehicle, road or traffic light to see its parameters. On a vehicle, *Show Current Route* highlights where it is going.
- **Edit → Edit Visualisation**, then set *Color vehicles by speed*: queues show up clearly.
- A "teleport" warning means a vehicle was stuck for 300 s and SUMO moved it ahead. A few are normal; many mean the demand is too high.
- Note that the first 15 minutes are warm-up, filling the network at 75% of peak flow.
