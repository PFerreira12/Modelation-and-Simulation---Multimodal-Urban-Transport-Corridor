"""Estimate in-network travel times per person for the paired Boavista runs."""

import argparse
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from analysis.compare_baseline import compare
from experiments.run_baseline import DEFAULT_OUT, validate
from src.simulation.summarise import SUMMARY_FILE

# INE, IMob 2017, Porto metropolitan area, figure 26. See docs/passengers.md.
CAR_OCCUPANCY = 1.56


def measure(folder: Path, occupancy: float) -> dict:
    if not math.isfinite(occupancy) or occupancy < 1:
        raise ValueError("Car occupancy must be finite and include the driver")
    network = yaml.safe_load((folder / "config_resolved.yaml").read_text())["network"]
    start = network["warm_up_s"]
    buses = pd.read_csv(folder / "bus_trips.csv", index_col="bus_id")
    if not buses.index.is_unique or not np.isfinite(buses.entry_time_s).all():
        raise ValueError(f"Invalid bus records in {folder}")
    buses = buses[buses.entry_time_s >= start]
    values = buses[["load_pax", "travel_time_s"]]
    if not np.isfinite(values).all().all() or (values < 0).any().any():
        raise ValueError(f"Invalid bus loads or durations in {folder}")
    cars = []
    bus_ids = set()
    for trip in ET.parse(folder / "tripinfo.xml").iter("tripinfo"):
        if float(trip.attrib["depart"]) < start:
            continue
        if trip.attrib["vType"] in network["bus_vtypes"]:
            bus_ids.add(trip.attrib["id"])
        elif trip.attrib["vType"] == "car":
            cars.append(float(trip.attrib["duration"]))
        else:
            raise ValueError(f"Unknown vehicle type in {folder}")
    if bus_ids != set(buses.index) or not np.isfinite(cars).all() or any(t < 0 for t in cars):
        raise ValueError(f"Inconsistent trips in {folder}")
    bus_people = buses.load_pax.sum()
    car_people = len(cars) * occupancy
    if not bus_people or not car_people:
        raise ValueError(f"Empty passenger sample in {folder}")
    bus_seconds = buses.travel_time_s.dot(buses.load_pax)
    car_seconds = sum(cars) * occupancy
    return dict(
        bus_trips=len(buses), car_trips=len(cars), car_occupancy=occupancy,
        bus_people=bus_people, car_people=car_people,
        bus_person_seconds=bus_seconds, car_person_seconds=car_seconds,
        bus_person_time_s=bus_seconds / bus_people,
        car_person_time_s=car_seconds / car_people,
        all_person_time_s=(bus_seconds + car_seconds) / (bus_people + car_people),
    )


def analyse(folder: Path, occupancy: float) -> pd.DataFrame:
    rows = pd.read_csv(folder / SUMMARY_FILE).to_dict("records")
    validate(rows)
    for row in rows:
        path = folder / "boavista" / row["label"] / f"{row['policy']}_{row['demand']}_{row['seed']}"
        stats = measure(path, occupancy)
        if any(row[key] != stats[key] for key in ("bus_trips", "car_trips")):
            raise ValueError(f"Trip counts differ from summary in {path}")
        row.update(stats)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=Path("results/processed/passengers"))
    parser.add_argument("--occupancy", type=float, default=CAR_OCCUPANCY)
    args = parser.parse_args()
    runs = analyse(args.folder, args.occupancy)
    table = compare(runs, passenger_times=True)
    table.insert(3, "car_occupancy", args.occupancy)
    args.out.mkdir(parents=True, exist_ok=True)
    runs.to_csv(args.out / "runs.csv", index=False)
    table.to_csv(args.out / "comparison.csv", index=False, float_format="%.6f")
    from analysis.plots import figures

    figures(table, compare(runs), args.out)


if __name__ == "__main__":
    main()
