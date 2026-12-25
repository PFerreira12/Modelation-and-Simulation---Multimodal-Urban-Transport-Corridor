"""Tests for the output writers."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from src.model.types import BusTripRecord, StopVisitRecord
from src.simulation.outputs import write_records, write_run_meta


def _rows(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


def test_header_is_written_even_without_records(tmp_path: Path) -> None:
    rows = _rows(write_records(tmp_path / "bus_trips.csv", BusTripRecord, []))
    assert rows[0][:3] == ["bus_id", "line_id", "line_type"]
    assert len(rows) == 1


def test_records_follow_field_order_and_none_is_empty(tmp_path: Path) -> None:
    record = StopVisitRecord(
        bus_id="b",
        line_id="L1",
        line_type="bus",
        stop_id="s",
        planned_arrival_s=None,
        arrival_s=10.0,
        departure_s=30.0,
        dwell_s=20.0,
        schedule_delay_s=None,
        load_pax=None,
    )
    header, row = _rows(write_records(tmp_path / "bus_stops.csv", StopVisitRecord, [record]))
    values = dict(zip(header, row))
    assert values["planned_arrival_s"] == ""
    assert values["dwell_s"] == "20.0"
    assert values["load_pax"] == ""


def test_floats_are_rounded_for_readability(tmp_path: Path) -> None:
    record = StopVisitRecord("b", "L1", "bus", "s", None, 10.0, 30.0, 20.0, 13.827837844012638, 40)
    header, row = _rows(write_records(tmp_path / "bus_stops.csv", StopVisitRecord, [record]))
    assert dict(zip(header, row))["schedule_delay_s"] == "13.828"


def test_run_meta_is_valid_json(tmp_path: Path) -> None:
    path = write_run_meta(tmp_path, {"seed": 3, "policy": "fixed"})
    assert json.loads(path.read_text(encoding="utf-8")) == {"policy": "fixed", "seed": 3}
