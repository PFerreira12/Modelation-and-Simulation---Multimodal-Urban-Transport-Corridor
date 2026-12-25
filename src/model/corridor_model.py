"""Mesa model of the corridor: owns the simulation loop and drives SUMO through an adapter.

One Mesa step is one SUMO step (``step_length_s``, 0.5 s on the current networks). Per step:

1. observe SUMO (state after the previous step),
2. update the bus agents from the observed events (insertions, stops, exits, positions),
3. build the frozen snapshot for the policy,
4. ask the policy for priority requests,
5. let each traffic-light controller check its requests against the safety envelope,
6. apply the resulting signal commands and advance SUMO by one step.

The model never imports TraCI: it talks to any object that satisfies ``Simulator``, which keeps
it testable with a fake simulator.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Protocol

import mesa

from src.model.agents.bus import BusAgent
from src.model.agents.tls_controller import TlsController
from src.model.config import ApproachConfig, BusSettings, SafetyParams
from src.model.policies.base import Policy
from src.model.timetable import ReferenceTimetable
from src.model.types import (
    ApproachState,
    BusTripRecord,
    Observation,
    PolicyLogRecord,
    SignalCommand,
    SignalPhase,
    Snapshot,
    StopVisitRecord,
)

logger = logging.getLogger(__name__)

# Tolerance for comparing simulation times (s); times are sums of 0.5 s steps.
_TIME_EPS_S = 1e-6


class Simulator(Protocol):
    """What the model needs from the traffic simulator."""

    def observe(self) -> Observation:
        """Return the current simulator state and the events of the last step."""
        ...

    def apply(self, commands: Sequence[SignalCommand]) -> None:
        """Apply signal commands before the next step."""
        ...

    def advance(self, target_time_s: float) -> None:
        """Simulate up to ``target_time_s`` seconds."""
        ...


class CorridorModel(mesa.Model):
    """Agent-based decision layer on top of a running SUMO simulation.

    Args:
        simulator: Started simulator (in production a ``TraciAdapter``).
        policy: Signal-control policy.
        buses: How buses are recognised and their load.
        step_length_s: Duration of one step (s); must equal SUMO's step length.
        end_s: Simulation horizon (s); the run stops when SUMO time reaches it.
        seed: Run seed for Mesa's random generator.
        safety: Safety envelope for the traffic-light controllers.
        timetable: Reference timetable of the run's demand level (empty if none).
        approaches: Monitored approaches whose queues enter the snapshot.
        programs: Signal program of each controlled light; one controller agent per light.

    Attributes:
        stop_visits: Completed stop visits, in order of departure (rows of ``bus_stops.csv``).
        bus_trips: Completed bus trips, in order of exit (rows of ``bus_trips.csv``).
        policy_log: Controller decisions, in time order (rows of ``policy_log.csv``).
        controllers: Traffic-light controller agents by light ID.
    """

    def __init__(
        self,
        simulator: Simulator,
        policy: Policy,
        *,
        buses: BusSettings,
        step_length_s: float,
        end_s: float,
        seed: int,
        safety: SafetyParams,
        timetable: ReferenceTimetable | None = None,
        approaches: Sequence[ApproachConfig] = (),
        programs: Mapping[str, Sequence[SignalPhase]] | None = None,
    ) -> None:
        super().__init__(rng=seed)
        self._simulator = simulator
        self._policy = policy
        self._bus_settings = buses
        self._approaches = tuple(approaches)
        self._timetable = timetable or ReferenceTimetable()
        self._step_length_s = step_length_s
        self._end_s = end_s
        self._buses: dict[str, BusAgent] = {}
        self.controllers = {
            tls_id: TlsController(self, tls_id=tls_id, program=program, safety=safety)
            for tls_id, program in (programs or {}).items()
        }
        self.time_s = 0.0
        self.stop_visits: list[StopVisitRecord] = []
        self.bus_trips: list[BusTripRecord] = []
        self.policy_log: list[PolicyLogRecord] = []

    @property
    def buses_in_network(self) -> int:
        """Number of bus agents still in the network."""
        return len(self._buses)

    def step(self) -> None:
        """Run one decision step and advance SUMO by ``step_length_s``."""
        observation = self._simulator.observe()
        self.time_s = observation.time_s
        self._sync_agents(observation)
        if self.time_s + _TIME_EPS_S >= self._end_s:
            self.running = False
            return
        snapshot = self._snapshot(observation)
        requests = self._policy.decide(snapshot)
        unknown = {request.tls_id for request in requests} - self.controllers.keys()
        if unknown:
            raise ValueError(f"Priority requested at lights without a controller: {unknown}")
        commands: list[SignalCommand] = []
        for tls_id, controller in self.controllers.items():
            own = [request for request in requests if request.tls_id == tls_id]
            new_commands, records = controller.enforce(own, snapshot)
            commands.extend(new_commands)
            self.policy_log.extend(records)
        self._simulator.apply(commands)
        self._simulator.advance(self.time_s + self._step_length_s)

    def run(self) -> None:
        """Step until the horizon is reached."""
        logger.info("Run started: horizon %.1f s, step %.2f s", self._end_s, self._step_length_s)
        self.run_model()
        logger.info(
            "Run finished at %.1f s after %d steps: %d bus trips done, %d buses still in network, "
            "%d priority activations",
            self.time_s,
            self.steps,
            len(self.bus_trips),
            self.buses_in_network,
            sum(controller.activations for controller in self.controllers.values()),
        )

    def _sync_agents(self, observation: Observation) -> None:
        for departed in observation.departed_buses:
            line_type = self._bus_settings.vtypes[departed.vtype]
            self._buses[departed.bus_id] = BusAgent(
                self,
                departed,
                line_type=line_type,
                load_pax=self._bus_settings.load_pax[line_type],
                timetable=self._timetable,
            )
        for arrival in observation.stop_arrivals:
            self._buses[arrival.bus_id].arrive_at_stop(arrival)
        for departure in observation.stop_departures:
            record = self._buses[departure.bus_id].depart_from_stop(departure)
            if record is not None:
                self.stop_visits.append(record)
        for position in observation.bus_positions:
            self._buses[position.bus_id].position = position
        # SUMO stamps an exit with the start of the step in which it happened (see types.py).
        exit_time_s = observation.time_s - self._step_length_s
        for vehicle_id in observation.arrived_ids:
            bus = self._buses.pop(vehicle_id, None)
            if bus is not None:
                self.bus_trips.append(bus.finish_trip(exit_time_s))
                bus.remove()

    def _snapshot(self, observation: Observation) -> Snapshot:
        return Snapshot(
            time_s=self.time_s,
            buses=tuple(bus.state() for bus in self._buses.values()),
            approaches=tuple(
                ApproachState(
                    approach_id=approach.approach_id,
                    tls_id=approach.tls_id,
                    role=approach.role,
                    queue_veh=sum(observation.jam_veh[d] for d in approach.detector_ids()),
                )
                for approach in self._approaches
            ),
            signals={signal.tls_id: signal for signal in observation.signals},
        )
