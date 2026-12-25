"""Verification of the bus logs against SUMO's own trip records on the toy corridor."""

from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from src.model.config import ScenarioConfig, load_network_config
from src.simulation.outputs import BUS_STOPS_FILE, BUS_TRIPS_FILE
from src.simulation.run import run_once
from src.simulation.sumo_command import TRIPINFO_FILE

STOPS_PER_TRIP = 2  # tests/fixtures/toy_corridor: each line serves 2 stops
DWELL_S = 20.0  # tests/fixtures/toy_corridor: stop duration in the route file


@pytest.fixture(scope="module")
def toy_run(scenario: ScenarioConfig, tmp_path_factory: pytest.TempPathFactory) -> Path:
    network = load_network_config("toy", scenario.networks_dir)
    return run_once(
        policy_name="fixed",
        demand="normal",
        seed=3,
        network=network,
        scenario=scenario,
        out_root=tmp_path_factory.mktemp("runs"),
    )


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_bus_trips_match_sumo_tripinfo(toy_run: Path) -> None:
    sumo = {
        trip.get("id"): trip
        for trip in ET.parse(toy_run / TRIPINFO_FILE).getroot().iter("tripinfo")
        if trip.get("vType") in ("bus", "metrobus")
    }
    trips = _csv(toy_run / BUS_TRIPS_FILE)
    assert {trip["bus_id"] for trip in trips} == set(sumo)
    assert {trip["line_type"] for trip in trips} == {"bus", "metrobus"}
    for trip in trips:
        reference = sumo[trip["bus_id"]]
        assert float(trip["entry_time_s"]) == float(reference.get("depart"))
        assert float(trip["exit_time_s"]) == float(reference.get("arrival"))
        assert float(trip["travel_time_s"]) == float(reference.get("duration"))
        assert int(trip["stops_served"]) == STOPS_PER_TRIP
        assert trip["total_delay_s"] != ""


def test_every_stop_visit_has_the_scheduled_dwell_and_a_delay(toy_run: Path) -> None:
    visits = _csv(toy_run / BUS_STOPS_FILE)
    assert visits
    for visit in visits:
        assert float(visit["dwell_s"]) == DWELL_S
        assert visit["schedule_delay_s"] != ""
        assert visit["load_pax"] in ("40", "80")
