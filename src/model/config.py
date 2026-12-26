"""Load and validate the YAML configuration of the Mesa layer.

Two kinds of files are read:

- ``config/scenarios.yaml``: settings shared by every run (SUMO binary, folders, demand levels,
  policies).
- ``config/networks/<name>.yaml``: the ID contract of one SUMO network (files, step length,
  horizon). Switching from the toy corridor to the real network means choosing another file.
  It points to ``config/signals/<name>.yaml``, which lists the network's signal groups and
  their monitored approaches.

All relative paths in the YAML files are resolved against the repository root.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from src.model.distributions import ClippedNormal, Distribution, Uniform
from src.model.signal_groups import Approach, GroupLight, QueueDetector, SignalGroup
from src.model.timetable import ReferenceTimetable
from src.model.types import LineType

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCENARIO_FILE = REPO_ROOT / "config" / "scenarios.yaml"
BACKENDS = ("traci", "libsumo")


class ConfigError(ValueError):
    """Raised when a configuration file is missing a key or holds an invalid value."""


@dataclass(frozen=True)
class ScenarioConfig:
    """Settings shared by every run.

    Attributes:
        sumo_binary: Name or path of the headless SUMO executable.
        backend: How Python talks to SUMO, one of ``BACKENDS``.
        default_network: Network used when the CLI gets no ``--network``.
        networks_dir: Folder holding the ``<name>.yaml`` network files.
        results_dir: Root folder for run outputs.
        demand: Demand levels by name, for example ``"peak"``.
        queue: Queue definition (detector thresholds).
        detection: When a bus requests priority.
        safety: Safety envelope of the signal-group controllers.
        conditional: Conditions of the S2 policy.
    """

    sumo_binary: str
    backend: str
    default_network: str
    networks_dir: Path
    results_dir: Path
    demand: dict[str, DemandLevel]
    queue: QueueSettings
    detection: DetectionParams
    safety: SafetyParams
    conditional: ConditionalParams


@dataclass(frozen=True)
class DemandLevel:
    """One demand level: the traffic (a generated or an existing route file) and the buses in it.

    Attributes:
        name: Name used on the command line and in the output folder.
        car_scale: Multiplier of the car demand given to Gabriel's route generator, or ``None``.
        route_file: Path of an existing route file, or ``None``. ``{seed}`` in the path is replaced
            by the run seed.
        initial_delay_s: Delay buses already have when they enter (s), ``None`` for no delay.
        load_pax: Passengers on board, ``None`` if loads are switched off.
    """

    name: str
    car_scale: float | None
    route_file: str | None
    initial_delay_s: Distribution | None = None
    load_pax: Distribution | None = None


@dataclass(frozen=True)
class ConditionalParams:
    """When a bus may ask for priority under S2 (proposal, section 5), and who wins a conflict.

    Attributes:
        use_delay: Whether the bus has to be late.
        delay_threshold_s: The bus's schedule delay must exceed this (s).
        use_queue: Whether the queues that would have to wait are checked.
        queue_threshold_veh: The busiest lane of every approach that would have to wait must
            queue fewer vehicles than this (veh). Where a detector holds fewer, a full detector
            already counts as too long.
        use_load: Whether the bus has to be full enough.
        load_threshold_pax: The load must exceed this (pax).
        competition: Name of the rule in ``src/model/policies/competition.py`` that decides
            between buses that need opposite greens.
    """

    use_delay: bool
    delay_threshold_s: float
    use_queue: bool
    queue_threshold_veh: float
    use_load: bool
    load_threshold_pax: float
    competition: str


@dataclass(frozen=True)
class DetectionParams:
    """When and how much priority a bus requests (used by S1 and S2).

    Attributes:
        detection_eta_s: A bus requests priority when its ETA to the stop line is below this (s).
        v_min_mps: Speed floor in the ETA formula, so a stopped bus has a finite ETA (m/s).
        clearance_margin_s: Green kept after the ETA so the bus clears the stop line (s).
    """

    detection_eta_s: float
    v_min_mps: float
    clearance_margin_s: float


@dataclass(frozen=True)
class SafetyParams:
    """Safety envelope enforced by every signal-group controller.

    Attributes:
        min_green_s: Shortest green for vehicles (s). Pedestrian minimums come from the signal
            group and always apply as well.
        max_extension_s: Longest single green extension (s).
        max_cross_red_s: An extension may not keep another green red for longer than this,
            yellow and all-red included (s).
        lockout_s: Minimum time between two priority activations at one group (s).
        cycle_recovery: Whether controllers bring a group back to its original schedule after
            a priority (see ``TlsController``).
    """

    min_green_s: float
    max_extension_s: float
    max_cross_red_s: float
    lockout_s: float
    cycle_recovery: bool


@dataclass(frozen=True)
class QueueSettings:
    """The single queue definition used by policies and KPIs (SUMO lane-area detectors).

    A vehicle is halting when slower than ``halting_speed_mps`` for at least ``halting_time_s``;
    it belongs to the queue (jam) if the gap to the next halting vehicle is at most
    ``jam_gap_m``. Queue length = number of vehicles in the jam on the detector.

    Attributes:
        detector_period_s: Aggregation interval of the detector output file (s).
        halting_speed_mps: E2 ``speedThreshold`` (m/s).
        halting_time_s: E2 ``timeThreshold`` (s).
        jam_gap_m: E2 ``jamThreshold`` (m).
        vehicle_spacing_m: Road length taken by one queued car, gap included (m). Used only to
            work out how many vehicles a detector holds.
    """

    detector_period_s: float
    halting_speed_mps: float
    halting_time_s: float
    jam_gap_m: float
    vehicle_spacing_m: float


@dataclass(frozen=True)
class BusSettings:
    """How buses are recognised in one network, and their timetable.

    Attributes:
        vtypes: SUMO vehicle type ID -> line type. Vehicles of other types are not bus agents.
        timetable_pattern: Path of the reference timetable (CSV), ``None`` if there is none.
            ``{demand}`` in the path is replaced by the level name.
    """

    vtypes: dict[str, LineType]
    timetable_pattern: str | None

    def timetable(self, demand: str) -> ReferenceTimetable:
        """Return the reference timetable of one demand level, empty if none is configured.

        Args:
            demand: Demand level name.

        Returns:
            The timetable.

        Raises:
            FileNotFoundError: If a timetable is configured but its file is missing.
        """
        if self.timetable_pattern is None:
            return ReferenceTimetable()
        path = _resolve(self.timetable_pattern.format(demand=demand))
        if not path.is_file():
            raise FileNotFoundError(
                f"Reference timetable not found for demand {demand!r}: {path}\n"
                "Check 'timetable' in the network configuration. On the real network the file is "
                "written by: python -m src.simulation.build_demand"
            )
        return ReferenceTimetable.from_csv(path)


@dataclass(frozen=True)
class NetworkConfig:
    """ID contract of one SUMO network.

    Attributes:
        name: Short network name, for example ``"toy"``.
        sumocfg: SUMO configuration file.
        route_file_pattern: Path of the network's own route files, with optional ``{demand}`` and
            ``{seed}`` placeholders. ``None`` if they come from the demand levels of the scenario.
        step_length_s: SUMO step length in seconds; one Mesa step lasts the same time.
        end_s: Simulation horizon in seconds.
        buses: Bus recognition and assumptions.
        groups: Signal groups the Mesa controllers may act on; other lights run untouched. Queues
            are measured on the approaches of these groups.
    """

    name: str
    sumocfg: Path
    route_file_pattern: str | None
    step_length_s: float
    end_s: float
    buses: BusSettings
    groups: tuple[SignalGroup, ...] = ()

    @property
    def light_ids(self) -> list[str]:
        """IDs of all lights in the controlled groups."""
        return [light.tls_id for group in self.groups for light in group.lights]


def load_scenario_config(path: Path = DEFAULT_SCENARIO_FILE) -> ScenarioConfig:
    """Read ``scenarios.yaml``.

    Args:
        path: Location of the scenario file.

    Returns:
        The validated scenario configuration.

    Raises:
        ConfigError: If a key is missing or a value is invalid.
    """
    data = _read_yaml(path)
    simulation = _require(data, "simulation", path)
    demand = _require(data, "demand", path)
    if not isinstance(demand, dict) or not demand:
        raise ConfigError(f"{path}: 'demand' must list at least one demand level.")
    queue = _require(data, "queue", path)
    detection = _require(data, "detection", path)
    safety = _require(data, "safety", path)
    conditional = _require(data, "conditional", path)
    competition = _require(conditional, "competition", path)  # YAML reads a bare off as False
    backend = str(_require(simulation, "backend", path))
    if backend not in BACKENDS:
        raise ConfigError(f"{path}: 'backend' must be one of {BACKENDS}, got {backend!r}.")
    return ScenarioConfig(
        sumo_binary=str(_require(simulation, "sumo_binary", path)),
        backend=backend,
        default_network=str(_require(simulation, "default_network", path)),
        networks_dir=_resolve(_require(simulation, "networks_dir", path)),
        results_dir=_resolve(_require(simulation, "results_dir", path)),
        demand={str(name): _demand_level(str(name), demand[name], path) for name in demand},
        queue=QueueSettings(
            detector_period_s=_positive_float(queue, "detector_period_s", path),
            halting_speed_mps=_positive_float(queue, "halting_speed_mps", path),
            halting_time_s=_positive_float(queue, "halting_time_s", path),
            jam_gap_m=_positive_float(queue, "jam_gap_m", path),
            vehicle_spacing_m=_positive_float(queue, "vehicle_spacing_m", path),
        ),
        detection=DetectionParams(
            detection_eta_s=_non_negative_float(detection, "detection_eta_s", path),
            v_min_mps=_positive_float(detection, "v_min_mps", path),
            clearance_margin_s=_non_negative_float(detection, "clearance_margin_s", path),
        ),
        safety=SafetyParams(
            min_green_s=_non_negative_float(safety, "min_green_s", path),
            max_extension_s=_non_negative_float(safety, "max_extension_s", path),
            max_cross_red_s=_positive_float(safety, "max_cross_red_s", path),
            lockout_s=_non_negative_float(safety, "lockout_s", path),
            cycle_recovery=_boolean(safety, "cycle_recovery", path),
        ),
        conditional=ConditionalParams(
            use_delay=_boolean(conditional, "use_delay", path),
            delay_threshold_s=_number(conditional, "delay_threshold_s", path),
            use_queue=_boolean(conditional, "use_queue", path),
            queue_threshold_veh=_non_negative_float(conditional, "queue_threshold_veh", path),
            use_load=_boolean(conditional, "use_load", path),
            load_threshold_pax=_non_negative_float(conditional, "load_threshold_pax", path),
            competition="off" if competition is False else str(competition),
        ),
    )


def load_network_config(name: str, networks_dir: Path) -> NetworkConfig:
    """Read ``<networks_dir>/<name>.yaml``.

    Args:
        name: Network name (file name without ``.yaml``).
        networks_dir: Folder holding the network files.

    Returns:
        The validated network configuration.

    Raises:
        ConfigError: If the file, a key or a referenced SUMO file is missing, or a value is invalid.
    """
    path = networks_dir / f"{name}.yaml"
    data = _read_yaml(path)
    network = NetworkConfig(
        name=str(_require(data, "name", path)),
        sumocfg=_resolve(_require(data, "sumocfg", path)),
        route_file_pattern=str(data["route_file"]) if "route_file" in data else None,
        step_length_s=_positive_float(data, "step_length_s", path),
        end_s=_positive_float(data, "end_s", path),
        buses=_bus_settings(_require(data, "buses", path), path),
        groups=_controlled_groups(data, path),
    )
    if len(set(network.light_ids)) != len(network.light_ids):
        raise ConfigError(f"{path}: a traffic light appears in more than one controlled group.")
    if not network.sumocfg.is_file():
        raise ConfigError(f"{path}: sumocfg not found: {network.sumocfg}")
    return network


def load_signal_groups(path: Path) -> dict[str, SignalGroup]:
    """Read a signal-group file (``config/signals/<name>.yaml``).

    Args:
        path: Location of the file.

    Returns:
        Group ID -> signal group, in file order.

    Raises:
        ConfigError: If a key is missing, a value is out of range or an ID appears twice.
    """
    groups = {}
    for entry in _require(_read_yaml(path), "groups", path):
        group_id = str(_require(entry, "id", path))
        minimums = _require(entry, "min_green_s", path)
        groups[group_id] = SignalGroup(
            group_id=group_id,
            lights=tuple(
                GroupLight(str(_require(light, "id", path)), frozenset(light.get("crossings", ())))
                for light in _require(entry, "lights", path)
            ),
            min_green_s={
                int(phase): _non_negative_float(minimums, phase, path) for phase in minimums
            },
            approaches=tuple(_approach(item, path) for item in entry.get("approaches", ())),
        )
    ids = [approach.approach_id for group in groups.values() for approach in group.approaches]
    if len(set(ids)) != len(ids):
        raise ConfigError(f"{path}: approach IDs must be unique.")
    return groups


def _approach(data: dict[str, Any], path: Path) -> Approach:
    approach_id = str(_require(data, "id", path))
    detectors = tuple(
        QueueDetector(
            detector_id=f"{approach_id}_lane{number}",
            lanes=tuple(str(lane) for lane in _require(detector, "lanes", path)),
            start_m=_non_negative_float(detector, "start_m", path),
            length_m=_positive_float(detector, "length_m", path),
        )
        for number, detector in enumerate(_require(data, "detectors", path), 1)
    )
    if not detectors or not all(detector.lanes for detector in detectors):
        raise ConfigError(f"{path}: approach {approach_id!r} needs at least one lane.")
    return Approach(approach_id, int(_require(data, "phase", path)), detectors)


def _demand_level(name: str, data: dict[str, Any], path: Path) -> DemandLevel:
    if not isinstance(data, dict) or ("car_scale" in data) == ("route_file" in data):
        raise ConfigError(f"{path}: demand level {name!r} needs either car_scale or route_file.")
    load_pax = _distribution(data, "load_pax", path)
    if load_pax is not None and load_pax.min < 0:
        raise ConfigError(f"{path}: load_pax of demand level {name!r} must not be negative.")
    return DemandLevel(
        name=name,
        car_scale=_positive_float(data, "car_scale", path) if "car_scale" in data else None,
        route_file=str(data["route_file"]) if "route_file" in data else None,
        initial_delay_s=_distribution(data, "initial_delay_s", path),
        load_pax=load_pax,
    )


# Kind of distribution in the YAML -> the numbers it needs.
_DISTRIBUTIONS = {
    "normal": {"mean", "sd", "min", "max"},
    "uniform": {"min", "max"},
    "constant": {"value"},
}


def _distribution(data: dict[str, Any], key: str, path: Path) -> Distribution | None:
    """Read ``off`` (which YAML turns into False) or ``{kind: ..., <its numbers>}``."""
    entry = _require(data, key, path)
    if entry is False:
        return None
    kind = entry.get("kind") if isinstance(entry, dict) else None
    if kind not in _DISTRIBUTIONS or set(entry) != {"kind"} | _DISTRIBUTIONS[kind]:
        options = "; ".join(f"{k}: {', '.join(sorted(v))}" for k, v in _DISTRIBUTIONS.items())
        raise ConfigError(f"{path}: {key} must be off or have a kind and its numbers ({options}).")
    numbers = {name: _number(entry, name, path) for name in _DISTRIBUTIONS[kind]}
    if kind == "constant":
        return Uniform(numbers["value"], numbers["value"])
    if numbers["min"] > numbers["max"] or numbers.get("sd", 0) < 0:
        raise ConfigError(f"{path}: {key} needs min <= max and sd >= 0, got {entry}.")
    return ClippedNormal(**numbers) if kind == "normal" else Uniform(**numbers)


def _controlled_groups(data: dict[str, Any], path: Path) -> tuple[SignalGroup, ...]:
    if "signals" not in data:
        return ()
    signals_file = _resolve(_require(data, "signals", path))
    groups = load_signal_groups(signals_file)
    wanted = [str(group_id) for group_id in _require(data, "controlled_groups", path)]
    unknown = [group_id for group_id in wanted if group_id not in groups]
    if unknown:
        raise ConfigError(f"{path}: controlled_groups {unknown} are not in {signals_file}.")
    return tuple(groups[group_id] for group_id in wanted)


def _bus_settings(data: dict[str, Any], path: Path) -> BusSettings:
    raw_vtypes = _require(data, "vtypes", path)
    try:
        vtypes = {str(vtype): LineType(kind) for vtype, kind in raw_vtypes.items()}
    except ValueError as exc:
        valid = [kind.value for kind in LineType]
        raise ConfigError(f"{path}: unknown line type in 'buses' ({exc}); use {valid}.") from exc
    timetable = data.get("timetable")
    return BusSettings(
        vtypes=vtypes,
        timetable_pattern=None if timetable is None else str(timetable),
    )


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigError(f"Configuration file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: expected a mapping at the top level.")
    return data


def _require(data: dict[str, Any], key: str, path: Path) -> Any:
    if key not in data or data[key] is None:
        raise ConfigError(f"{path}: missing required key '{key}'.")
    return data[key]


def _positive_float(data: dict[str, Any], key: str, path: Path) -> float:
    value = _number(data, key, path)
    if value <= 0:
        raise ConfigError(f"{path}: '{key}' must be a positive number, got {value!r}.")
    return value


def _non_negative_float(data: dict[str, Any], key: str, path: Path) -> float:
    value = _number(data, key, path)
    if value < 0:
        raise ConfigError(f"{path}: '{key}' must be zero or positive, got {value!r}.")
    return value


def _boolean(data: dict[str, Any], key: str, path: Path) -> bool:
    value = _require(data, key, path)
    if not isinstance(value, bool):
        raise ConfigError(f"{path}: '{key}' must be true or false, got {value!r}.")
    return value


def _number(data: dict[str, Any], key: str, path: Path) -> float:
    value = _require(data, key, path)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{path}: '{key}' must be a number, got {value!r}.")
    return float(value)


def _resolve(relative_or_absolute: str | Path) -> Path:
    path = Path(relative_or_absolute)
    return path if path.is_absolute() else REPO_ROOT / path
