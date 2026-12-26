# Multimodal Urban Transport Corridor Simulation

University project for the course Simulation and Modelling (FEUP). It simulates about 3 km of Avenida da Boavista in Porto, with cars and buses, and compares three traffic-signal policies:

| Policy | Name in the commands | Rule |
|---|---|---|
| S0 | `fixed` | The signals follow a fixed plan. |
| S1 | `bus_priority` | Every bus that approaches a signal asks for priority. |
| S2 | `conditional` | Only late buses ask, and only if the queues that would have to wait are short. |

[SUMO](https://eclipse.dev/sumo/) simulates the traffic. [Mesa](https://mesa.readthedocs.io/) holds the agents (buses and signal controllers) and their decisions. TraCI, SUMO's control interface, connects the two in every step of 0.5 s:

```
SUMO state -> bus agents -> policy -> signal controllers -> SUMO signals
```

## Quick start

```
conda env create -f environment.yml
conda activate ms-corridor
python build_and_run.py
```

The script checks the installation, builds the demand, runs the three policies briefly and prints a summary. SUMO comes with the environment. Details: [docs/how_to_build_and_run.md](docs/how_to_build_and_run.md).

One full run:

```
python -m src.simulation.run --policy conditional --demand peak --seed 1
```

## Documentation

| Page | Content |
|---|---|
| [docs/how_to_build_and_run.md](docs/how_to_build_and_run.md) | Installation and first check |
| [docs/running_experiments.md](docs/running_experiments.md) | Single runs, batches, changing settings, watching the traffic |
| [docs/GUIDE_FOR_PEDRO.md](docs/GUIDE_FOR_PEDRO.md) | Every setting, suggested experiments, what is left to do |
| [docs/output_schema.md](docs/output_schema.md) | Every output file and column |
| [docs/ODD.md](docs/ODD.md) | Description of the model (ODD protocol), with assumptions and limitations |
| [gabriel_sumo_osm/REPORT.md](gabriel_sumo_osm/REPORT.md) | Road network, signal plans and car demand |

## Where things are

| Folder or file | Content |
|---|---|
| `build_and_run.py` | Checks the installation and runs everything briefly |
| `config/scenarios.yaml` | All settings: demand levels, detection, signal safety, S2 conditions |
| `config/networks/`, `config/signals/`, `config/timetables/` | Network, signal groups and test timetables |
| `gabriel_sumo_osm/` | SUMO network of Avenida da Boavista and the scripts that build it |
| `src/model/` | Mesa model: agents (`agents/`) and policies (`policies/`) |
| `src/integration/` | Connection to SUMO |
| `src/simulation/` | Commands: `build_demand`, `run`, `summarise` |
| `data/demand/` | Generated demand (not in git) |
| `results/raw/` | Results of the runs (not in git) |
| `experiments/`, `analysis/` | Reserved for the experiment and analysis scripts |
| `tests/` | Automated tests and the small test network |

## Tests

```
python -m pytest tests/integration/test_cli_smoke.py     # under a minute
python -m pytest                                         # everything, about 10 minutes
```
