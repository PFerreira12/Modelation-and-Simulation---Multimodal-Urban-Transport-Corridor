"""Command-line entry point: one simulation run = one policy x one demand level x one seed.

Example::

    python -m src.simulation.run --policy fixed --demand normal --seed 1

Any setting of ``config/scenarios.yaml`` can be changed for one run, under its own label::

    python -m src.simulation.run --policy conditional --demand peak --seed 1 \\
        --label delay60 --set conditional.delay_threshold_s=60

Outputs go to ``<out>/<network>/<label>/<policy>_<demand>_<seed>/`` (docs/output_schema.md).
"""

from __future__ import annotations

import argparse
import dataclasses
import logging
import re
import time
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path

from src.integration.detectors import write_detector_file
from src.integration.traci_adapter import TraciAdapter, installed_sumo_version
from src.model.config import (
    DEFAULT_SCENARIO_FILE,
    ConfigError,
    NetworkConfig,
    ScenarioConfig,
    load_network_config,
    load_scenario_config,
    pinned_sumo_version,
)
from src.model.corridor_model import CorridorModel
from src.model.policies import POLICY_NAMES, build_policy
from src.model.signal_groups import (
    GroupPlan,
    QueueDetector,
    SignalGroupError,
    build_plan,
    check_in_step,
)
from src.model.types import BusTripRecord, PolicyLogRecord, StopVisitRecord
from src.simulation.build_demand import route_file
from src.simulation.outputs import (
    BUS_STOPS_FILE,
    BUS_TRIPS_FILE,
    POLICY_LOG_FILE,
    RUN_META_FILE,
    git_state,
    package_versions,
    write_records,
    write_run_meta,
)
from src.simulation.run_folder import (
    DEFAULT_LABEL,
    STARTUP_SETTINGS,
    check_label,
    resolved_config,
    write_config,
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
    label: str = DEFAULT_LABEL,
    end_s: float | None = None,
    any_sumo_version: bool = False,
) -> Path:
    """Run one simulation through the Mesa layer and write all outputs.

    Args:
        policy_name: One of ``POLICY_NAMES``.
        demand: Demand level name.
        seed: Run seed (SUMO and Mesa).
        network: Network ID contract.
        scenario: Shared scenario settings.
        out_root: Root folder; the run writes into
            ``out_root/<network>/<label>/<policy>_<demand>_<seed>/``.
        label: Name of the setup.
        end_s: Horizon override (s); defaults to ``network.end_s``.
        any_sumo_version: Accept another SUMO version than the one in ``environment.yml``.

    Returns:
        The run folder.

    Raises:
        ConfigError: If the demand level, the policy or its competition rule is unknown, SUMO has
            another version, or the label already holds runs of another setup.
        FileNotFoundError: If SUMO, the route file or the timetable does not exist.
        SignalGroupError: If the signal programs do not match the signal groups.
        UnsafeSignalsError: If the signal audit found a violation. The outputs are written first.
    """
    if demand not in scenario.demand:
        raise ConfigError(f"Unknown demand {demand!r}; expected one of {list(scenario.demand)}.")
    # The checks come first, so that a run that cannot start does not touch existing results.
    routes = route_file(network, scenario.demand[demand], seed)
    timetable = network.buses.timetable(demand)
    policy = build_policy(policy_name, scenario)
    horizon_s = network.end_s if end_s is None else end_s
    sumo_version = installed_sumo_version(scenario.backend, scenario.sumo_binary)
    check_sumo_version(sumo_version, any_version=any_sumo_version)
    timetable_file = network.buses.timetable_file(demand)
    config = resolved_config(
        scenario,
        dataclasses.replace(network, end_s=horizon_s),
        sumo_version=sumo_version,
        run={"policy": policy_name, "demand": demand, "seed": seed},
        run_files=[routes, *([timetable_file] if timetable_file else [])],
    )
    label_dir = out_root / network.name / label
    check_label(label_dir, config)
    out_dir = label_dir / f"{policy_name}_{demand}_{seed}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / RUN_META_FILE).unlink(missing_ok=True)  # written last: marks a finished run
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
        programs = adapter.signal_programs(network.light_ids)
        plans = [build_plan(group, programs) for group in network.groups]
        states = adapter.signal_states(network.light_ids)
        check_in_step(network.groups, {state.tls_id: state for state in states})
        if policy_name == "conditional":
            _warn_about_s2_limits(plans, scenario, has_timetable=bool(timetable.offsets_s))
        write_config(out_dir, config)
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
            "label": label,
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
            "sumo_version": f"SUMO {sumo_version}",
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


def check_sumo_version(found: str, *, any_version: bool) -> None:
    """Stop if SUMO is not the version the team agreed on.

    The same run gives different results with another version, so results of different versions
    must never be mixed.

    Args:
        found: Version that would be used.
        any_version: Only log a warning.

    Raises:
        ConfigError: If the version differs and ``any_version`` is false.
    """
    pinned = pinned_sumo_version()
    if found == pinned:
        return
    message = f"SUMO {found} is installed, but environment.yml asks for {pinned}."
    if not any_version:
        raise ConfigError(
            f"{message} Results change with the version. Install the right one with: "
            "conda env update -f environment.yml --prune\n"
            "To run anyway, add --any-sumo-version and never mix these results with others."
        )
    logger.warning("%s Never mix these results with others.", message)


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
    parser = argparse.ArgumentParser(
        description="Run one corridor simulation (SUMO + Mesa).",
        epilog="--set, --end and --config need a --label, so that the label "
        f"{DEFAULT_LABEL!r} always holds the settings of config/scenarios.yaml. Only "
        f"{' and '.join(STARTUP_SETTINGS)} can be set without one: they do not change results.",
    )
    parser.add_argument("--policy", required=True, choices=POLICY_NAMES)
    parser.add_argument("--demand", required=True, help="demand level, e.g. low, normal, peak")
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--network", help="network config name (default: from scenarios.yaml)")
    parser.add_argument("--config", type=Path, default=DEFAULT_SCENARIO_FILE)
    parser.add_argument("--out", type=Path, help="results root (default: from scenarios.yaml)")
    parser.add_argument("--label", type=_label, help="name of this setup (folder of its results)")
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="change one setting of the scenario file for this run, e.g. "
        "conditional.delay_threshold_s=60 (repeat for more)",
    )
    parser.add_argument("--end", type=_positive_s, help="override the simulation horizon (s)")
    parser.add_argument(
        "--any-sumo-version",
        action="store_true",
        help="run even if SUMO is not the version in environment.yml",
    )
    args = parser.parse_args(argv)
    names = {override.partition("=")[0].strip() for override in args.set}
    new_setup = names - set(STARTUP_SETTINGS)
    if args.label is None and (
        new_setup or args.end is not None or args.config != DEFAULT_SCENARIO_FILE
    ):
        parser.error("--set, --end and --config need --label NAME")

    logging.basicConfig(level=logging.INFO, format=_LOG_FORMAT)
    logging.getLogger("MESA").setLevel(logging.WARNING)  # Mesa logs every step at INFO

    try:
        scenario = load_scenario_config(args.config, args.set)
        run_once(
            policy_name=args.policy,
            demand=args.demand,
            seed=args.seed,
            network=load_network_config(
                args.network or scenario.default_network, scenario.networks_dir
            ),
            scenario=scenario,
            out_root=args.out or scenario.results_dir,
            label=args.label or DEFAULT_LABEL,
            end_s=args.end,
            any_sumo_version=args.any_sumo_version,
        )
    except (ConfigError, FileNotFoundError, SignalGroupError, UnsafeSignalsError) as error:
        logger.error("%s", error)
        return 1
    return 0


def _label(text: str) -> str:
    """Accept names that are safe as a folder name on every system."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", text):
        raise argparse.ArgumentTypeError("use letters, digits, '_', '-' and '.' only")
    return text


def _positive_s(text: str) -> float:
    value = float(text)
    if not 0 < value < float("inf"):
        raise argparse.ArgumentTypeError("must be a positive number of seconds")
    return value


if __name__ == "__main__":
    raise SystemExit(main())
