"""Tests for BusAgent state: planned departure, schedule delay, stop and trip records."""

from __future__ import annotations

import mesa

from src.model.agents.bus import BusAgent
from src.model.timetable import ReferenceTimetable
from src.model.types import DepartedBus, LineType, StopArrival, StopDeparture

TIMETABLE = ReferenceTimetable({("L1", "stop_A"): 50.0, ("L1", "END"): 200.0})


def _bus(timetable: ReferenceTimetable = TIMETABLE, depart_delay_s: float = 2.0) -> BusAgent:
    departed = DepartedBus(
        "bus_L1.0", "bus", "L1", departure_s=102.0, depart_delay_s=depart_delay_s
    )
    return BusAgent(
        mesa.Model(rng=1), departed, line_type=LineType.BUS, load_pax=40, timetable=timetable
    )


def test_planned_departure_removes_the_insertion_delay() -> None:
    bus = _bus()
    assert bus.planned_departure_s == 100.0
    assert bus.entry_time_s == 102.0


def test_delay_is_unknown_until_the_first_checkpoint() -> None:
    assert _bus().state().schedule_delay_s is None


def test_stop_arrival_updates_delay_and_state() -> None:
    bus = _bus()
    bus.arrive_at_stop(StopArrival("bus_L1.0", "stop_A", arrival_s=165.0))
    state = bus.state()
    assert state.schedule_delay_s == 15.0
    assert state.line_type is LineType.BUS
    assert state.load_pax == 40


def test_stop_departure_produces_a_complete_visit_record() -> None:
    bus = _bus()
    bus.arrive_at_stop(StopArrival("bus_L1.0", "stop_A", arrival_s=165.0))
    record = bus.depart_from_stop(StopDeparture("bus_L1.0", "stop_A", departure_s=185.0))
    assert record is not None
    assert (record.planned_arrival_s, record.arrival_s, record.departure_s) == (150.0, 165.0, 185.0)
    assert record.dwell_s == 20.0
    assert record.schedule_delay_s == 15.0
    assert record.line_type == "bus"


def test_departure_without_matching_arrival_is_skipped() -> None:
    bus = _bus()
    assert bus.depart_from_stop(StopDeparture("bus_L1.0", "stop_A", departure_s=185.0)) is None
    bus.arrive_at_stop(StopArrival("bus_L1.0", "stop_A", arrival_s=165.0))
    assert bus.depart_from_stop(StopDeparture("bus_L1.0", "stop_B", departure_s=185.0)) is None


def test_trip_record_with_reference_travel_time() -> None:
    bus = _bus()
    bus.arrive_at_stop(StopArrival("bus_L1.0", "stop_A", arrival_s=165.0))
    bus.depart_from_stop(StopDeparture("bus_L1.0", "stop_A", departure_s=185.0))
    trip = bus.finish_trip(exit_time_s=330.0)
    assert trip.travel_time_s == 228.0
    assert trip.planned_travel_time_s == 200.0
    assert trip.total_delay_s == 30.0
    assert trip.stops_served == 1


def test_trip_record_without_timetable_has_no_delay() -> None:
    trip = _bus(timetable=ReferenceTimetable()).finish_trip(exit_time_s=330.0)
    assert trip.planned_travel_time_s is None
    assert trip.total_delay_s is None
