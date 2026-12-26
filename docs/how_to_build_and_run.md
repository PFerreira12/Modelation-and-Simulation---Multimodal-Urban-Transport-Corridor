# How to build and run

One script checks the installation, builds the demand, runs the three policies briefly and prints a summary. It works on Windows and Linux, with the same numbers on both.

## 1. Install (once)

You need [conda](https://docs.conda.io/projects/conda/en/latest/user-guide/install/index.html) (Miniconda is enough) and [git](https://git-scm.com/downloads). SUMO does not have to be installed: it comes with the environment.

```
git clone https://github.com/PFerreira12/Modelation-and-Simulation---Multimodal-Urban-Transport-Corridor.git
cd Modelation-and-Simulation---Multimodal-Urban-Transport-Corridor
conda env create -f environment.yml
conda activate ms-corridor
```

Without conda, use Python 3.11 in a new virtual environment and run `python -m pip install -r requirements.txt`. The versions are the same.

## 2. Run

```
python build_and_run.py
```

It takes about half a minute (28 s on a Windows 11 laptop, 19 s on Linux):

| Step | What it does | If it fails |
|---|---|---|
| 1. Environment | Compares Python and every package with `environment.yml` | Lists the differences and the commands that fix them |
| 2. Demand | Builds the cars and buses of the three demand levels, and the bus timetable, in `data/demand/boavista/` | Shows the error and stops |
| 3. Three runs | S0 fixed signals, S1 bus priority, S2 conditional priority: peak demand, seed 1, 30 simulated minutes | Shows the error and stops |
| 4. Summary | Prints one line per policy | Shows the error and stops |

The last lines look like this:

```
policy              bus time loss (s)   car time loss (s)          priorities           teleports        signals safe
S0 fixed                       71.067              90.384                   0                   0                True
S1 bus_priority                 49.73              80.821                  74                   0                True
S2 conditional                 57.469              85.752                  46                   0                True

Everything works. Short test runs, not results. Files: ...
```

*Time loss* is the mean time lost per trip by driving slower than the ideal speed. *Signals safe* must be `True`.

**These are not results.** The runs are short and use one seed. They only show that everything works. The files are in `results/raw/boavista/quick_check/`, which the script empties each time.

## 3. Next

- Full runs, other settings, batches, and watching the traffic in a window: [running_experiments.md](running_experiments.md)
- What the output files contain: [output_schema.md](output_schema.md)
- How the model works: [ODD.md](ODD.md)
