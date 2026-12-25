"""Bridge between the Mesa model and a running SUMO simulation.

This is the only module of the Mesa layer that talks to TraCI. It reuses the lazy TraCI import
of ``sumo_interface`` so that code without SUMO installed can still be imported and tested.

Timing convention: ``observe()`` returns the state after SUMO executed the step that ended at
the current time ``t``. Commands applied before ``advance(t + dt)`` take effect during that next
step.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Collection, Sequence
from types import TracebackType

from src.integration.sumo_interface import _get_traci
from src.model.types import (
    BusPosition,
    DepartedBus,
    Observation,
    SignalCommand,
    SignalPhase,
    SignalState,
    StopArrival,
    StopDeparture,
)

logger = logging.getLogger(__name__)

# Upcoming stops inspected to find the next real bus stop (a waypoint may come first).
_STOPS_LOOKAHEAD = 2


class TraciAdapter:
    """Start, observe, advance and close one SUMO simulation through TraCI.

    Use it as a context manager so that the TraCI connection is always closed::

        with TraciAdapter(command, bus_vtypes={"bus"}) as adapter:
            ...

    Args:
        command: Full SUMO command line (binary first), as built by ``build_sumo_command``.
        bus_vtypes: SUMO vehicle type IDs that are reported as buses.
        detector_ids: Lane-area detectors whose jam length is read every step.
        controlled_tls: Traffic lights whose state is read and which commands may change.
    """

    def __init__(
        self,
        command: Sequence[str],
        *,
        bus_vtypes: Collection[str],
        detector_ids: Sequence[str] = (),
        controlled_tls: Sequence[str] = (),
    ) -> None:
        self._command = list(command)
        self._bus_vtypes = frozenset(bus_vtypes)
        self._detector_ids = tuple(detector_ids)
        self._controlled_tls = tuple(controlled_tls)
        self._buses_in_network: dict[str, None] = {}  # insertion-ordered set
        self._current_stop: dict[str, str] = {}  # bus ID -> bus stop it is dwelling at
        self._previous_time_s = 0.0
        self._running = False

    def __enter__(self) -> TraciAdapter:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def start(self) -> None:
        """Launch SUMO and open the TraCI connection."""
        logger.info("Starting SUMO: %s", " ".join(self._command))
        _get_traci().start(self._command)
        self._running = True

    def observe(self) -> Observation:
        """Read the current simulation state, the bus events of the last step and the queues.

        Stop times are SUMO's own records (``StopData.arrival`` / ``StopData.depart``). Queues
        are ``lanearea.getJamLengthVehicle``: vehicles in the jam, which per interval matches
        ``maxJamLengthInVehicles`` of the detector output (checked on 2026-11-10).

        Returns:
            The observation at the current simulation time.
        """
        traci = _get_traci()
        simulation = traci.simulation
        time_s = float(simulation.getTime())
        departed = tuple(
            self._departed_bus(vehicle_id)
            for vehicle_id in simulation.getDepartedIDList()
            if self._is_bus(vehicle_id)
        )
        self._buses_in_network.update(dict.fromkeys(bus.bus_id for bus in departed))
        arrived = tuple(simulation.getArrivedIDList())
        gone = set(arrived)  # left the network this step: TraCI can no longer query them
        # Departures first: a bus may leave one stop and reach the next within the same step.
        stop_departures = self._stop_departures(simulation.getStopEndingVehiclesIDList(), gone)
        stop_arrivals = self._stop_arrivals(simulation.getStopStartingVehiclesIDList(), gone)
        for vehicle_id in arrived:
            self._buses_in_network.pop(vehicle_id, None)
            self._current_stop.pop(vehicle_id, None)
        self._previous_time_s = time_s
        return Observation(
            time_s=time_s,
            departed_buses=departed,
            stop_arrivals=stop_arrivals,
            stop_departures=stop_departures,
            arrived_ids=arrived,
            jam_veh={
                detector_id: int(traci.lanearea.getJamLengthVehicle(detector_id))
                for detector_id in self._detector_ids
            },
            bus_positions=tuple(self._bus_position(bus_id) for bus_id in self._buses_in_network),
            signals=tuple(self._signal_state(tls_id) for tls_id in self._controlled_tls),
        )

    def signal_programs(self) -> dict[str, tuple[SignalPhase, ...]]:
        """Return the running program of every controlled light, read from SUMO.

        Returns:
            Phases (state string and duration) per traffic light ID.
        """
        trafficlight = _get_traci().trafficlight
        programs = {}
        for tls_id in self._controlled_tls:
            program_id = trafficlight.getProgram(tls_id)
            (logic,) = [
                logic
                for logic in trafficlight.getAllProgramLogics(tls_id)
                if logic.programID == program_id
            ]
            programs[tls_id] = tuple(
                SignalPhase(state=phase.state, duration_s=float(phase.duration))
                for phase in logic.phases
            )
        return programs

    def apply(self, commands: Sequence[SignalCommand]) -> None:
        """Set the remaining duration of the current phase, as decided by the controllers.

        Args:
            commands: Signal commands of this step.
        """
        trafficlight = _get_traci().trafficlight
        for command in commands:
            trafficlight.setPhaseDuration(command.tls_id, command.remaining_s)

    def advance(self, target_time_s: float) -> None:
        """Simulate up to ``target_time_s`` seconds (one step when it is ``now + step``).

        Args:
            target_time_s: Absolute simulation time to reach (s).
        """
        _get_traci().simulationStep(target_time_s)

    def sumo_version(self) -> str:
        """Return the version string reported by the running SUMO, for example ``"SUMO 1.28.0"``."""
        return str(_get_traci().getVersion()[1])

    def _is_bus(self, vehicle_id: str) -> bool:
        return _get_traci().vehicle.getTypeID(vehicle_id) in self._bus_vtypes

    def _bus_position(self, bus_id: str) -> BusPosition:
        vehicle = _get_traci().vehicle
        speed_mps = float(vehicle.getSpeed(bus_id))
        at_stop = bool(vehicle.isAtBusStop(bus_id))
        for tls_id, link_index, distance_m, link_state in vehicle.getNextTLS(bus_id):
            if tls_id in self._controlled_tls:
                return BusPosition(
                    bus_id,
                    speed_mps,
                    at_stop,
                    tls_id,
                    link_index,
                    float(distance_m),
                    link_state,
                    stop_before_tls=self._distance_to_next_stop_m(bus_id) < distance_m,
                )
        return BusPosition(bus_id, speed_mps, at_stop)

    @staticmethod
    def _distance_to_next_stop_m(bus_id: str) -> float:
        """Driving distance to the end of the bus's next bus stop (infinite if there is none).

        Route waypoints without a lane (``ptlines2flows`` "jump" stops over gaps in a line's
        route) are not bus stops and are skipped.
        """
        traci = _get_traci()
        for stop in traci.vehicle.getStops(bus_id, _STOPS_LOOKAHEAD):
            if not stop.lane:
                continue
            lane_index = int(stop.lane.rsplit("_", 1)[1])
            edge_id = traci.lane.getEdgeID(stop.lane)
            distance_m = traci.vehicle.getDrivingDistance(bus_id, edge_id, stop.endPos, lane_index)
            return distance_m if distance_m >= 0 else math.inf  # negative = not ahead on route
        return math.inf

    @staticmethod
    def _signal_state(tls_id: str) -> SignalState:
        traci = _get_traci()
        trafficlight = traci.trafficlight
        return SignalState(
            tls_id=tls_id,
            phase_index=int(trafficlight.getPhase(tls_id)),
            spent_s=float(trafficlight.getSpentDuration(tls_id)),
            remaining_s=float(trafficlight.getNextSwitch(tls_id)) - traci.simulation.getTime(),
        )

    @staticmethod
    def _departed_bus(vehicle_id: str) -> DepartedBus:
        vehicle = _get_traci().vehicle
        return DepartedBus(
            bus_id=vehicle_id,
            vtype=vehicle.getTypeID(vehicle_id),
            line_id=vehicle.getLine(vehicle_id),
            departure_s=float(vehicle.getDeparture(vehicle_id)),
            depart_delay_s=float(vehicle.getDepartDelay(vehicle_id)),
        )

    def _stop_arrivals(self, vehicle_ids: Sequence[str], gone: set[str]) -> tuple[StopArrival, ...]:
        """Buses that started dwelling at a bus stop (route waypoints are not bus stops)."""
        arrivals = []
        for vehicle_id in vehicle_ids:
            if vehicle_id not in self._buses_in_network or vehicle_id in gone:
                continue
            current = _get_traci().vehicle.getStops(vehicle_id, 1)[0]  # the stop being served
            if current.stoppingPlaceID:
                self._current_stop[vehicle_id] = current.stoppingPlaceID
                arrivals.append(
                    StopArrival(vehicle_id, current.stoppingPlaceID, float(current.arrival))
                )
        return tuple(arrivals)

    def _stop_departures(
        self, vehicle_ids: Sequence[str], gone: set[str]
    ) -> tuple[StopDeparture, ...]:
        """Buses that left a bus stop.

        A bus that ends its last stop and leaves the network in the same step can no longer be
        queried; its departure is stamped with the start of the step (SUMO's own convention).
        """
        departures = []
        for vehicle_id in vehicle_ids:
            stop_id = self._current_stop.pop(vehicle_id, None)
            if stop_id is None:
                continue  # not a bus, or a route waypoint rather than a bus stop
            if vehicle_id in gone:
                departure_s = self._previous_time_s
            else:
                departure_s = float(_get_traci().vehicle.getStops(vehicle_id, -1)[-1].depart)
            departures.append(StopDeparture(vehicle_id, stop_id, departure_s))
        return tuple(departures)

    def close(self) -> None:
        """Close the TraCI connection; SUMO then writes its output files. Safe to call twice."""
        if not self._running:
            return
        try:
            _get_traci().close()
        finally:
            self._running = False
