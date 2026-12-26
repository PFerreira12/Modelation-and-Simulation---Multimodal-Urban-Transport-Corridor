"""Command-line entry point: one simulation run = one policy x one demand level x one seed.

Example::

    python -m src.simulation.run --policy fixed --demand normal --seed 1

Outputs go to ``<out>/<policy>_<demand>_<seed>/`` (column reference: docs/output_schema.md).
"""

from __future__ import annotations

import argparse
import dataclasses
import logging
import time
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path

from src.integration.detectors import write_detector_file
from src.integration.traci_adapter import TraciAdapter
from src.model.config import (
    DEFAULT_SCENARIO_FILE,
    NetworkConfig,
    ScenarioConfig,
    load_network_config,
    load_scenario_config,
)
from src.model.corridor_model import CorridorModel
from src.model.policies import POLICY_NAMES, build_policy
from src.model.signal_groups import GroupPlan, QueueDetector, build_plan, check_in_step
from src.model.types import BusTripRecord, PolicyLogRecord, StopVisitRecord
from src.simulation.build_demand import route_file
from src.simulation.outputs import (
    BUS_STOPS_FILE,
    BUS_TRIPS_FILE,
    POLICY_LOG_FILE,
    git_state,
    package_versions,
    write_records,
    write_run_meta,
)
from src.simulation.signal_audit import (
    SIGNAL_RECORD_ADDITIONAL_FILE,
    SIGNAL_RECORD_FILE,
    SignalAudit,
    audit_signals,
    write_signal_record_request,
)
from src.simulation.sumo_command import (
    DETECTORS_ADDITIONAL_FILE,
    DETECTORS_OUTPUT_FILE,
    build_sumo_command,
)

logger = logging.getLogger(__name__)

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


class UnsafeSignalsError(RuntimeError):
    """Raised after a run in which the signal audit found a safety violation."""


def run_once(
    *,
    policy_name: str,
    demand: str,
    seed: int,
    network: NetworkConfig,
    scenario: ScenarioConfig,
    out_root: Path,
    end_s: float | None = None,
) -> Path:
    """Run one simulation through the Mesa layer and write all outputs.

    Args:
        policy_name: One of ``POLICY_NAMES``.
        demand: Demand level name.
        seed: Run seed (SUMO and Mesa).
        network: Network ID contract.
        scenario: Shared scenario settings.
        out_root: Root folder; the run writes into ``out_root/<policy>_<demand>_<seed>/``.
        end_s: Horizon override (s); defaults to ``network.end_s``.

    Returns:
        The run folder.

    Raises:
        ValueError: If the demand level, the policy or its competition rule is unknown.
        FileNotFoundError: If the route file or the timetable does not exist.
        UnsafeSignalsError: If the signal audit found a violation. The outputs are written first.
    """
    if demand not in scenario.demand:
        raise ValueError(f"Unknown demand {demand!r}; expected one of {list(scenario.demand)}.")
    # These come first, so that a missing file or a wrong name stops the run before it writes.
    routes = route_file(network, scenario.demand[demand], seed)
    timetable = network.buses.timetable(demand)
    policy = build_policy(policy_name, scenario)
    horizon_s = network.end_s if end_s is None else end_s
    out_dir = out_root / f"{policy_name}_{demand}_{seed}"
    out_dir.mkdir(parents=True, exist_ok=True)
    detectors = [
        detector
        for group in network.groups
        for approach in group.approaches
        for detector in approach.detectors
    ]
    extra_files = prepare_detectors(detectors, scenario, out_dir)
    if network.groups:
        request_file = out_dir.resolve() / SIGNAL_RECORD_ADDITIONAL_FILE
        write_signal_record_request(
            request_file, network.light_ids, out_dir.resolve() / SIGNAL_RECORD_FILE
        )
        extra_files = [*extra_files, request_file]
    command = build_sumo_command(
        network,
        route_file=routes,
        seed=seed,
        out_dir=out_dir,
        sumo_binary=scenario.sumo_binary,
        end_s=horizon_s,
        extra_additional_files=extra_files,
    )
    started = time.perf_counter()
    with TraciAdapter(
        command,
        bus_vtypes=network.buses.vtypes.keys(),
        detector_ids=[detector.detector_id for detector in detectors],
        observed_tls=[group.lights[0].tls_id for group in network.groups],
        backend=scenario.backend,
    ) as adapter:
        sumo_version = adapter.sumo_version()
        programs = adapter.signal_programs(network.light_ids)
        plans = [build_plan(group, programs) for group in network.groups]
        states = adapter.signal_states(network.light_ids)
        check_in_step(network.groups, {state.tls_id: state for state in states})
        if policy_name == "conditional":
            _warn_about_s2_limits(plans, scenario, has_timetable=bool(timetable.offsets_s))
        model = CorridorModel(
            adapter,
            policy,
            buses=network.buses,
            step_length_s=network.step_length_s,
            end_s=horizon_s,
            seed=seed,
            safety=scenario.safety,
            vehicle_spacing_m=scenario.queue.vehicle_spacing_m,
            timetable=timetable,
            initial_delay=scenario.demand[demand].initial_delay_s,
            load=scenario.demand[demand].load_pax,
            plans=plans,
        )
        model.run()
    audit = (
        audit_signals(out_dir / SIGNAL_RECORD_FILE, plans, programs, model.time_s)
        if plans
        else SignalAudit()
    )
    write_records(out_dir / BUS_STOPS_FILE, StopVisitRecord, model.stop_visits)
    write_records(out_dir / BUS_TRIPS_FILE, BusTripRecord, model.bus_trips)
    write_records(out_dir / POLICY_LOG_FILE, PolicyLogRecord, model.policy_log)
    write_run_meta(
        out_dir,
        {
            "policy": policy_name,
            "demand": demand,
            "seed": seed,
            "network": network.name,
            "demand_level": dataclasses.asdict(scenario.demand[demand]),
            "route_file": str(routes),
            "step_length_s": network.step_length_s,
            "end_s": horizon_s,
            "backend": scenario.backend,
            "controlled_groups": [group.group_id for group in network.groups],
            "signal_audit": dataclasses.asdict(audit),
            "detection": dataclasses.asdict(scenario.detection),
            "safety": dataclasses.asdict(scenario.safety),
            "conditional": dataclasses.asdict(scenario.conditional),
            "activations": {g: c.activations for g, c in model.controllers.items()},
            "final_drift_s": {g: round(c.drift_s, 3) for g, c in model.controllers.items()},
            "sumo_command": command,
            "sumo_version": sumo_version,
            "versions": package_versions(),
            "git": git_state(),
            "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "wall_time_s": round(time.perf_counter() - started, 3),
            "buses_unfinished": model.buses_in_network,
        },
    )
    logger.info("Outputs written to %s", out_dir)
    if not audit.is_safe:
        raise UnsafeSignalsError(f"Unsafe signals, do not use this run ({out_dir}): {audit}")
    return out_dir


def _warn_about_s2_limits(
    plans: Iterable[GroupPlan], scenario: ScenarioConfig, *, has_timetable: bool
) -> None:
    """Log where S2 can never give priority, or uses a lower queue threshold than configured."""
    if scenario.conditional.use_delay and not has_timetable:
        logger.warning("No reference timetable: S2 only knows the delay buses enter with")
    if not scenario.conditional.use_queue:
        return
    threshold_veh = scenario.conditional.queue_threshold_veh
    not_monitored, short = [], []
    for plan in plans:
        if len(plan.vehicle_phases) < 2:
            continue  # mid-block crossing: no vehicles have to wait for the bus
        monitored = {approach.phase_index for approach in plan.group.approaches}
        if plan.vehicle_phases - monitored:
            not_monitored.append(plan.group.group_id)
        for approach in plan.group.approaches:
            capacity_veh = approach.capacity_veh(scenario.queue.vehicle_spacing_m)
            if capacity_veh < threshold_veh:
                short.append(f"{approach.approach_id} ({capacity_veh})")
    if not_monitored:
        logger.warning("S2 cannot grant priority at %s: queues are not monitored", not_monitored)
    if short:
        logger.warning(
            "S2 queue threshold of %g veh lowered to what the detector holds at: %s",
            threshold_veh,
            ", ".join(short),
        )


def prepare_detectors(
    detectors: Sequence[QueueDetector], scenario: ScenarioConfig, out_dir: Path
) -> list[Path]:
    """Write the queue detector file into the run folder.

    Returns:
        The additional files to load (none without detectors).
    """
    if not detectors:
        return []
    detector_file = out_dir / DETECTORS_ADDITIONAL_FILE
    write_detector_file(
        detector_file,
        detectors,
        queue=scenario.queue,
        output_file=out_dir.resolve() / DETECTORS_OUTPUT_FILE,
    )
    return [detector_file.resolve()]


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and run one simulation.

    Args:
        argv: Arguments without the program name; ``None`` reads ``sys.argv``.

    Returns:
        Process exit code (0 on success).
    """
    parser = argparse.ArgumentParser(description="Run one corridor simulation (SUMO + Mesa).")
    parser.add_argument("--policy", required=True, choices=POLICY_NAMES)
    parser.add_argument("--demand", required=True, help="demand level, e.g. low, normal, peak")
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--network", help="network config name (default: from scenarios.yaml)")
    parser.add_argument("--config", type=Path, default=DEFAULT_SCENARIO_FILE)
    parser.add_argument("--out", type=Path, help="results root (default: from scenarios.yaml)")
    parser.add_argument("--end", type=float, help="override the simulation horizon (s)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format=_LOG_FORMAT)
    logging.getLogger("MESA").setLevel(logging.WARNING)  # Mesa logs every step at INFO

    scenario = load_scenario_config(args.config)
    network = load_network_config(args.network or scenario.default_network, scenario.networks_dir)
    run_once(
        policy_name=args.policy,
        demand=args.demand,
        seed=args.seed,
        network=network,
        scenario=scenario,
        out_root=args.out or scenario.results_dir,
        end_s=args.end,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
