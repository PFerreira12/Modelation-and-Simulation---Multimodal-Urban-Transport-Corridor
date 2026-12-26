"""Tests for loading and validating the YAML configuration."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.model.config import (
    DEFAULT_SCENARIO_FILE,
    RANGES,
    REPO_ROOT,
    ConfigError,
    ScenarioConfig,
    load_network_config,
    load_scenario_config,
    load_signal_groups,
    pinned_sumo_version,
    scenario_settings,
)
from src.model.distributions import ClippedNormal, Distribution, Uniform
from src.model.types import LineType

BUSES = """
buses:
  vtypes: {bus: bus}
"""


def _network_file(
    tmp_path: Path, *, buses: str = BUSES, route_file: str = "r.xml", step: str = "1"
) -> None:
    (tmp_path / "net.sumocfg").write_text("<configuration/>", encoding="utf-8")
    (tmp_path / "net.yaml").write_text(
        f"name: net\n"
        f"sumocfg: {tmp_path / 'net.sumocfg'}\n"
        f"route_file: {route_file}\n"
        f"step_length_s: {step}\n"
        f"end_s: 60\n"
        f"warm_up_s: 0\n"
        f"{buses}",
        encoding="utf-8",
    )


def test_repository_scenario_config_loads() -> None:
    scenario = load_scenario_config()
    assert list(scenario.demand) == ["low", "normal", "peak"]
    assert scenario.networks_dir == REPO_ROOT / "config" / "networks"


@pytest.mark.parametrize(
    "demand, message",
    [
        ("{}", "at least one"),
        ("{peak: {}}", "either car_scale or route_file"),
        ("{peak: {car_scale: 0.4, route_file: r.xml}}", "either car_scale or route_file"),
        ("{peak: 0.4}", "either car_scale or route_file"),
        ("{peak: {car_scale: 0, initial_delay_s: off, load_pax: off}}", "car_scale"),
        ("{peak: {car_scale: 1, load_pax: off}}", "initial_delay_s"),
        ("{peak: {car_scale: 1, initial_delay_s: off, load_pax: off, bus: 2}}", "unknown setting"),
    ],
)
def test_invalid_demand_levels_are_rejected(tmp_path: Path, demand: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        _scenario_with_demand(tmp_path, demand)


def _scenario_with_demand(tmp_path: Path, demand: str) -> ScenarioConfig:
    text = DEFAULT_SCENARIO_FILE.read_text(encoding="utf-8")
    config = tmp_path / "scenarios.yaml"
    text = text.replace("\ndemand:", "\nold_demand:") + f"\ndemand: {demand}\n"
    config.write_text(text, encoding="utf-8")
    return load_scenario_config(config)


@pytest.mark.parametrize(
    "entry, expected",
    [
        ("off", None),
        ("{kind: constant, value: 30}", Uniform(30.0, 30.0)),
        ("{kind: uniform, min: -10, max: 60}", Uniform(-10.0, 60.0)),
        ("{kind: normal, mean: 45, sd: 40, min: 0, max: 90}", ClippedNormal(45.0, 40.0, 0.0, 90.0)),
    ],
)
def test_initial_delay_can_be_written_in_four_ways(
    tmp_path: Path, entry: str, expected: Distribution | None
) -> None:
    demand = f"{{peak: {{car_scale: 1, initial_delay_s: {entry}, load_pax: off}}}}"
    level = _scenario_with_demand(tmp_path, demand).demand["peak"]
    assert (level.initial_delay_s, level.load_pax) == (expected, None)


@pytest.mark.parametrize(
    "entry, message",
    [
        ("30", "must be off or have a kind"),
        ("{kind: gamma, mean: 3}", "must be off or have a kind"),
        ("{kind: normal, mean: 30, sd: 5}", "must be off or have a kind"),
        ("{kind: uniform, min: 60, max: 0}", "min <= max"),
        ("{kind: normal, mean: 9, sd: -1, min: 0, max: 9}", "load_pax sd must be from 0 to 200"),
        ("{kind: constant, value: -5}", "load_pax value must be from 0 to 200"),
    ],
)
def test_invalid_distributions_are_rejected(tmp_path: Path, entry: str, message: str) -> None:
    demand = f"{{peak: {{car_scale: 1, initial_delay_s: off, load_pax: {entry}}}}}"
    with pytest.raises(ConfigError, match=message):
        _scenario_with_demand(tmp_path, demand)


def test_negative_spread_of_the_initial_delay_is_rejected() -> None:
    entry = "{kind: normal, mean: 9, sd: -1, min: 0, max: 9}"
    with pytest.raises(ConfigError, match="sd >= 0"):
        load_scenario_config(overrides=[f"demand.peak.initial_delay_s={entry}"])


_NUMBERS = [
    (f"{'demand.peak' if section == 'demand' else section}.{key}", limits)
    for section, settings in RANGES.items()
    for key, limits in settings.items()
]


@pytest.mark.parametrize("name, limits", _NUMBERS, ids=[name for name, _ in _NUMBERS])
def test_numbers_are_accepted_only_within_their_range(
    name: str, limits: tuple[float, float]
) -> None:
    drawn = name.endswith(("initial_delay_s", "load_pax"))
    entry = "{{kind: constant, value: {}}}" if drawn else "{}"
    for value in limits:
        load_scenario_config(overrides=[f"{name}={entry.format(value)}"])
    for value in (limits[0] - 0.01, limits[1] + 0.01, ".nan"):
        with pytest.raises(ConfigError, match=f"{name.split('.')[-1]}.* must be from"):
            load_scenario_config(overrides=[f"{name}={entry.format(value)}"])


@pytest.mark.parametrize("name, limits", _NUMBERS, ids=[name for name, _ in _NUMBERS])
def test_the_yaml_comments_show_the_real_ranges(name: str, limits: tuple[float, float]) -> None:
    text = DEFAULT_SCENARIO_FILE.read_text(encoding="utf-8")
    shown = re.search(rf"\b{name.split('.')[-1]}\b.* {limits[0]:g} to {limits[1]:g}\b", text)
    assert shown, f"the comment of {name} must say '{limits[0]:g} to {limits[1]:g}'"


def test_overrides_change_only_the_named_settings() -> None:
    base = scenario_settings(load_scenario_config())
    overrides = [
        "conditional.delay_threshold_s=60",
        "conditional.competition=off",
        "safety.cycle_recovery=false",
        "demand.peak.initial_delay_s=off",
        "demand.normal.load_pax={kind: uniform, min: 0, max: 40}",
    ]
    base["conditional"].update(delay_threshold_s=60.0, competition="off")
    base["safety"]["cycle_recovery"] = False
    base["demand"]["peak"]["initial_delay_s"] = False
    base["demand"]["normal"]["load_pax"] = {"kind": "uniform", "min": 0.0, "max": 40.0}
    assert scenario_settings(load_scenario_config(overrides=overrides)) == base


@pytest.mark.parametrize(
    "override, message",
    [
        ("conditional.delay_treshold_s=60", "there is no setting.*delay_threshold_s"),
        ("delay_threshold_s=60", "there is no setting"),
        ("conditional.delay_threshold_s.x=60", "there is no setting"),
        ("conditional.delay_threshold_s", "missing required key"),
        ("conditional.delay_threshold_s=late", "must be a number"),
        ("conditional.use_load=13", "must be true or false"),
        ("conditional=60", "must hold settings"),
        ("demand.peak.load_pax={kind: normal", "not valid YAML"),
    ],
)
def test_wrong_overrides_are_rejected(override: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_scenario_config(overrides=[override])


def test_misspelt_setting_in_the_file_is_rejected(tmp_path: Path) -> None:
    text = DEFAULT_SCENARIO_FILE.read_text(encoding="utf-8")
    path = tmp_path / "scenarios.yaml"
    path.write_text(text.replace("\nsafety:", "\nsafety:\n  lockout: 5"), encoding="utf-8")
    with pytest.raises(ConfigError, match=r"unknown setting \['lockout'\] in 'safety'"):
        load_scenario_config(path)


def test_pinned_sumo_version_is_read_from_the_environment_file() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", pinned_sumo_version())


def test_toy_network_config_loads() -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    assert network.step_length_s == 0.5
    assert network.sumocfg.is_file()


def test_toy_bus_settings_map_vtypes_to_line_types() -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    assert network.buses.vtypes == {"bus": LineType.BUS, "metrobus": LineType.METROBUS}
    assert network.buses.timetable("peak").planned_offset_s("L1", "END") is not None


@pytest.mark.parametrize("bad_value", ["0", "-0.5", "fast", "true"])
def test_non_positive_or_non_numeric_step_length_is_rejected(
    tmp_path: Path, bad_value: str
) -> None:
    _network_file(tmp_path, step=bad_value)
    with pytest.raises(ConfigError, match="step_length_s"):
        load_network_config("net", tmp_path)


def test_missing_key_is_reported_with_its_name(tmp_path: Path) -> None:
    (tmp_path / "incomplete.yaml").write_text("name: incomplete\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="sumocfg"):
        load_network_config("incomplete", tmp_path)


def test_missing_network_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_network_config("does_not_exist", tmp_path)


def test_bus_settings_without_timetable_give_an_empty_timetable(tmp_path: Path) -> None:
    _network_file(tmp_path)
    network = load_network_config("net", tmp_path)
    assert network.buses.timetable_pattern is None
    assert network.buses.timetable("normal").planned_offset_s("L1", "END") is None


@pytest.mark.parametrize(
    "buses, message",
    [
        ("buses:\n  vtypes: {bus: tram}\n", "unknown line type"),
        ("buses:\n  timetable: t.csv\n", "vtypes"),
    ],
)
def test_invalid_bus_settings_are_rejected(tmp_path: Path, buses: str, message: str) -> None:
    _network_file(tmp_path, buses=buses)
    with pytest.raises(ConfigError, match=message):
        load_network_config("net", tmp_path)


def test_timetable_pattern_loads_one_file_per_demand_level(tmp_path: Path) -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    normal = network.buses.timetable("normal").planned_offset_s("L1", "END")
    peak = network.buses.timetable("peak").planned_offset_s("L1", "END")
    assert normal is not None and peak is not None and normal != peak


def test_missing_timetable_for_a_demand_level_is_reported(tmp_path: Path) -> None:
    _network_file(tmp_path, buses=BUSES + "  timetable: missing_{demand}.csv\n")
    network = load_network_config("net", tmp_path)
    with pytest.raises(FileNotFoundError, match="missing_peak.csv"):
        network.buses.timetable("peak")


def test_toy_approaches_load_with_one_detector_per_lane() -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    approaches = [approach for group in network.groups for approach in group.approaches]
    assert len(approaches) == 12
    assert [d.detector_id for d in approaches[0].detectors] == ["J1_EB_lane1", "J1_EB_lane2"]
    assert {d.length_m for a in approaches for d in a.detectors} == {80.0}
    assert approaches[0].capacity_veh(vehicle_spacing_m=7.0) == 11


def test_toy_controls_one_light_per_group() -> None:
    network = load_network_config("toy", load_scenario_config().networks_dir)
    assert [group.group_id for group in network.groups] == ["J1", "J2", "J3"]
    assert network.light_ids == ["J1", "J2", "J3"]


def _signals_file(tmp_path: Path, second_light: str) -> str:
    path = tmp_path / "signals.yaml"
    path.write_text(
        "groups:\n"
        "  - {id: A, min_green_s: {0: 8}, lights: [{id: a, crossings: [1]}]}\n"
        f"  - {{id: B, min_green_s: {{0: 8}}, lights: [{{id: {second_light}}}]}}\n",
        encoding="utf-8",
    )
    return f"signals: {path}\n"


@pytest.mark.parametrize(
    "controlled, second_light, message",
    [("[A, Z]", "b", "not in"), ("[A, B]", "a", "more than one controlled group")],
)
def test_unknown_groups_and_shared_lights_are_rejected(
    tmp_path: Path, controlled: str, second_light: str, message: str
) -> None:
    signals = _signals_file(tmp_path, second_light) + f"controlled_groups: {controlled}\n"
    _network_file(tmp_path, buses=BUSES + signals)
    with pytest.raises(ConfigError, match=message):
        load_network_config("net", tmp_path)


def test_signal_groups_load_minimums_and_crossing_links(tmp_path: Path) -> None:
    signals = _signals_file(tmp_path, "b") + "controlled_groups: [A]\n"
    _network_file(tmp_path, buses=BUSES + signals)
    (group,) = load_network_config("net", tmp_path).groups
    assert group.min_green_s == {0: 8.0}
    assert group.lights[0].crossing_links == {1}


def test_unknown_backend_is_rejected(tmp_path: Path) -> None:
    text = (REPO_ROOT / "config" / "scenarios.yaml").read_text(encoding="utf-8")
    path = tmp_path / "scenarios.yaml"
    path.write_text(text.replace("backend: traci", "backend: telnet"), encoding="utf-8")
    with pytest.raises(ConfigError, match="backend"):
        load_scenario_config(path)


def test_sumo_gui_without_traci_is_rejected() -> None:
    gui = "simulation.sumo_binary=sumo-gui"
    assert load_scenario_config(overrides=[gui]).sumo_binary == "sumo-gui"
    with pytest.raises(ConfigError, match="sumo-gui needs 'backend: traci'"):
        load_scenario_config(overrides=[gui, "simulation.backend=libsumo"])


APPROACH = "{id: A, phase: 0, detectors: [{start_m: 0, length_m: 50, lanes: [x_0]}]}"


@pytest.mark.parametrize(
    "approaches, message",
    [
        (f"{APPROACH}, {APPROACH}", "unique"),
        (APPROACH.replace("50", "0"), "length_m"),
        (APPROACH.replace("[x_0]", "[]"), "at least one lane"),
        ("{id: A, phase: 0, detectors: []}", "at least one lane"),
    ],
)
def test_invalid_approaches_are_rejected(tmp_path: Path, approaches: str, message: str) -> None:
    path = tmp_path / "signals.yaml"
    path.write_text(
        f"groups:\n  - {{id: X, min_green_s: {{0: 0}}, lights: [{{id: X}}], "
        f"approaches: [{approaches}]}}\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match=message):
        load_signal_groups(path)
