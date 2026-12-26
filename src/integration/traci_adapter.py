"""Bridge between the Mesa model and a running SUMO simulation.

This is the only module of the Mesa layer that talks to SUMO. Two backends with the same API are
supported: ``traci`` (SUMO in its own process, commands over a socket) and ``libsumo`` (SUMO inside
the Python process, faster). Both are imported only when a run starts, so code without SUMO
installed can still be imported and tested.

Timing convention: ``observe()`` returns the state after SUMO executed the step that ended at
the current time ``t``. Commands applied before ``advance(t + dt)`` take effect during that next
step.
"""

from __future__ import annotations

import logging
import math
import shutil
import subprocess
from collections.abc import Collection, Sequence
from importlib import import_module
from pathlib import Path
from types import ModuleType, TracebackType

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
    UpcomingLight,
)

logger = logging.getLogger(__name__)

# Upcoming stops inspected to find the next real bus stop (a waypoint may come first).
_STOPS_LOOKAHEAD = 2


def _load_backend(name: str) -> ModuleType:
    if name == "traci":
        return _get_traci()
    try:
        return import_module(name)
    except ImportError as exc:
        raise RuntimeError(
            f"SUMO backend {name!r} is not installed. Update the environment with "
            "`conda env update -f environment.yml`, or use the 'traci' backend."
        ) from exc


def installed_sumo_version(backend: str, sumo_binary: str) -> str:
    """Return the version of the SUMO a run would use, without starting a simulation.

    Args:
        backend: ``"traci"`` or ``"libsumo"``.
        sumo_binary: Name or path of the SUMO executable (used by ``traci`` only).

    Returns:
        The version, for example ``"1.28.0"``.

    Raises:
        FileNotFoundError: If the executable does not exist.
    """
    if backend == "libsumo":
        return str(_load_backend(backend).getVersion()[1]).split()[-1]
    program = shutil.which(sumo_binary)
    if program is None:
        raise FileNotFoundError(
            f"SUMO program {sumo_binary!r} not found. Activate the environment first: "
            "conda activate ms-corridor"
        )
    # On Windows sumo-gui prints no version, so the sumo installed next to it is asked instead.
    command = [str(Path(program).with_name("sumo")), "--version"]
    output = subprocess.run(command, check=True, capture_output=True, text=True).stdout
    return output.splitlines()[0].split()[-1]  # "Eclipse SUMO sumo 1.28.0"


class TraciAdapter:
    """Start, observe, advance and close one SUMO simulation.

    Use it as a context manager so that the simulation is always closed::

        with TraciAdapter(command, bus_vtypes={"bus"}) as adapter:
            ...

    Args:
        command: Full SUMO command line (binary first), as built by ``build_sumo_command``.
        bus_vtypes: SUMO vehicle type IDs that are reported as buses.
        detector_ids: Lane-area detectors whose jam length is read every step.
        observed_tls: Traffic lights whose state is read every step.
        backend: ``"traci"`` or ``"libsumo"``.
    """

    def __init__(
        self,
        command: Sequence[str],
        *,
        bus_vtypes: Collection[str],
        detector_ids: Sequence[str] = (),
        observed_tls: Sequence[str] = (),
        backend: str = "traci",
    ) -> None:
        self._command = list(command)
        self._bus_vtypes = frozenset(bus_vtypes)
        self._detector_ids = tuple(detector_ids)
        self._observed_tls = tuple(observed_tls)
        self._traci = _load_backend(backend)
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
        """Launch SUMO and connect to it."""
        logger.info("Starting SUMO: %s", " ".join(self._command))
        self._traci.start(self._command)
        self._running = True

    def observe(self) -> Observation:
        """Read the current simulation state, the bus events of the last step and the queues.

        Stop times are SUMO's own records (``StopData.arrival`` / ``StopData.depart``). Queues
        are ``lanearea.getJamLengthVehicle``: all vehicles standing in a jam on the detector. Added
        up over an interval they equal ``jamLengthInVehiclesSum`` of the detector output (checked
        by ``tests/integration/test_queues.py``).

        Returns:
            The observation at the current simulation time.
        """
        traci = self._traci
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
            signals=tuple(self.signal_states(self._observed_tls)),
        )

    def signal_programs(self, tls_ids: Collection[str]) -> dict[str, tuple[SignalPhase, ...]]:
        """Return the running program of some traffic lights, read from SUMO.

        Args:
            tls_ids: SUMO traffic light IDs.

        Returns:
            Phases (state string and duration) per traffic light ID.
        """
        trafficlight = self._traci.trafficlight
        programs = {}
        for tls_id in tls_ids:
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

    def signal_states(self, tls_ids: Collection[str]) -> list[SignalState]:
        """Return the current phase of some traffic lights, in the given order.

        Args:
            tls_ids: SUMO traffic light IDs.

        Returns:
            One state per light.
        """
        trafficlight = self._traci.trafficlight
        time_s = self._traci.simulation.getTime()
        return [
            SignalState(
                tls_id=tls_id,
                phase_index=int(trafficlight.getPhase(tls_id)),
                spent_s=float(trafficlight.getSpentDuration(tls_id)),
                remaining_s=float(trafficlight.getNextSwitch(tls_id)) - time_s,
            )
            for tls_id in tls_ids
        ]

    def apply(self, commands: Sequence[SignalCommand]) -> None:
        """Set the remaining duration of the current phase, as decided by the controllers.

        Args:
            commands: Signal commands of this step.
        """
        trafficlight = self._traci.trafficlight
        for command in commands:
            trafficlight.setPhaseDuration(command.tls_id, command.remaining_s)

    def advance(self, target_time_s: float) -> None:
        """Simulate up to ``target_time_s`` seconds (one step when it is ``now + step``).

        Args:
            target_time_s: Absolute simulation time to reach (s).
        """
        self._traci.simulationStep(target_time_s)

    def _is_bus(self, vehicle_id: str) -> bool:
        return self._traci.vehicle.getTypeID(vehicle_id) in self._bus_vtypes

    def _bus_position(self, bus_id: str) -> BusPosition:
        vehicle = self._traci.vehicle
        return BusPosition(
            bus_id=bus_id,
            speed_mps=float(vehicle.getSpeed(bus_id)),
            lights=tuple(
                UpcomingLight(tls_id, int(link_index), float(distance_m))
                for tls_id, link_index, distance_m, _ in vehicle.getNextTLS(bus_id)
            ),
            distance_to_stop_m=(
                0.0 if vehicle.isAtBusStop(bus_id) else self._distance_to_next_stop_m(bus_id)
            ),
        )

    def _distance_to_next_stop_m(self, bus_id: str) -> float:
        """Driving distance to the end of the bus's next bus stop (infinite if there is none).

        Route waypoints without a lane (``ptlines2flows`` "jump" stops over gaps in a line's
        route) are not bus stops and are skipped.
        """
        traci = self._traci
        for stop in traci.vehicle.getStops(bus_id, _STOPS_LOOKAHEAD):
            if not stop.lane:
                continue
            lane_index = int(stop.lane.rsplit("_", 1)[1])
            edge_id = traci.lane.getEdgeID(stop.lane)
            distance_m = traci.vehicle.getDrivingDistance(bus_id, edge_id, stop.endPos, lane_index)
            return distance_m if distance_m >= 0 else math.inf  # negative = not ahead on route
        return math.inf

    def _departed_bus(self, vehicle_id: str) -> DepartedBus:
        vehicle = self._traci.vehicle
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
            current = self._traci.vehicle.getStops(vehicle_id, 1)[0]  # the stop being served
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
                departure_s = float(self._traci.vehicle.getStops(vehicle_id, -1)[-1].depart)
            departures.append(StopDeparture(vehicle_id, stop_id, departure_s))
        return tuple(departures)

    def close(self) -> None:
        """End the simulation; SUMO then writes its output files. Safe to call twice."""
        if not self._running:
            return
        try:
            self._traci.close()
        finally:
            self._running = False
