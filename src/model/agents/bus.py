"""Bus agent: operational state of one bus (schedule delay, load, stops served)."""

from __future__ import annotations

import logging

import mesa

from src.model.timetable import END_CHECKPOINT, ReferenceTimetable, schedule_delay_s
from src.model.types import (
    BusApproach,
    BusState,
    BusTripRecord,
    DepartedBus,
    LineType,
    StopArrival,
    StopDeparture,
    StopVisitRecord,
)

logger = logging.getLogger(__name__)


class BusAgent(mesa.Agent):
    """One bus (conventional or MetroBus) from insertion until it leaves the network.

    SUMO moves the bus; the agent keeps what SUMO does not know: how late the bus is and how many
    passengers it carries. The delay is known when the bus enters and updated at every stop that
    has a reference time. An initial delay only moves the bus's schedule back; it does not change
    when or how the bus drives.

    Args:
        model: The Mesa model the agent belongs to.
        departed: Insertion event read from SUMO.
        line_type: Conventional bus or MetroBus.
        initial_delay_s: Delay the bus already had when it reached the network (s).
        load_pax: Passengers on board during the whole trip, ``None`` if unknown.
        timetable: Reference timetable (may be empty).
    """

    def __init__(
        self,
        model: mesa.Model,
        departed: DepartedBus,
        *,
        line_type: LineType,
        initial_delay_s: float,
        load_pax: int | None,
        timetable: ReferenceTimetable,
    ) -> None:
        super().__init__(model)
        self.bus_id = departed.bus_id
        self.line_id = departed.line_id
        self.line_type = line_type
        self.load_pax = load_pax
        self.initial_delay_s = initial_delay_s
        self.entry_time_s = departed.departure_s
        self.schedule_delay_s = departed.depart_delay_s + initial_delay_s
        self.planned_departure_s = departed.departure_s - self.schedule_delay_s
        self.speed_mps = 0.0
        self.approach: BusApproach | None = None
        self._timetable = timetable
        self._current_stop: StopArrival | None = None
        self._stops_served = 0

    def state(self) -> BusState:
        """Return the frozen view of this bus that policies receive."""
        return BusState(
            bus_id=self.bus_id,
            line_id=self.line_id,
            line_type=self.line_type,
            schedule_delay_s=self.schedule_delay_s,
            load_pax=self.load_pax,
            speed_mps=self.speed_mps,
            approach=self.approach,
        )

    def arrive_at_stop(self, arrival: StopArrival) -> None:
        """Start a stop visit and update the schedule delay at this checkpoint.

        Args:
            arrival: Stop arrival event read from SUMO.
        """
        self._current_stop = arrival
        offset = self._timetable.planned_offset_s(self.line_id, arrival.stop_id)
        delay = schedule_delay_s(arrival.arrival_s, self.planned_departure_s, offset)
        if delay is not None:
            self.schedule_delay_s = delay

    def depart_from_stop(self, departure: StopDeparture) -> StopVisitRecord | None:
        """Close the current stop visit.

        Args:
            departure: Stop departure event read from SUMO.

        Returns:
            The record for ``bus_stops.csv``, or ``None`` if no matching arrival was seen.
        """
        arrival = self._current_stop
        if arrival is None or arrival.stop_id != departure.stop_id:
            logger.warning("%s left stop %s without a matching arrival", self.bus_id, departure)
            return None
        self._current_stop = None
        self._stops_served += 1
        offset = self._timetable.planned_offset_s(self.line_id, arrival.stop_id)
        return StopVisitRecord(
            bus_id=self.bus_id,
            line_id=self.line_id,
            line_type=self.line_type.value,
            stop_id=arrival.stop_id,
            planned_arrival_s=None if offset is None else self.planned_departure_s + offset,
            arrival_s=arrival.arrival_s,
            departure_s=departure.departure_s,
            dwell_s=departure.departure_s - arrival.arrival_s,
            schedule_delay_s=schedule_delay_s(arrival.arrival_s, self.planned_departure_s, offset),
            load_pax=self.load_pax,
        )

    def finish_trip(self, exit_time_s: float) -> BusTripRecord:
        """Close the trip when the bus leaves the network.

        Args:
            exit_time_s: Time the bus left the network (s).

        Returns:
            The record for ``bus_trips.csv``.
        """
        planned_travel_s = self._timetable.planned_offset_s(self.line_id, END_CHECKPOINT)
        return BusTripRecord(
            bus_id=self.bus_id,
            line_id=self.line_id,
            line_type=self.line_type.value,
            planned_departure_s=self.planned_departure_s,
            entry_time_s=self.entry_time_s,
            exit_time_s=exit_time_s,
            travel_time_s=exit_time_s - self.entry_time_s,
            planned_travel_time_s=planned_travel_s,
            total_delay_s=schedule_delay_s(exit_time_s, self.planned_departure_s, planned_travel_s),
            stops_served=self._stops_served,
            load_pax=self.load_pax,
            initial_delay_s=self.initial_delay_s,
        )
