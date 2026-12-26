"""Checks of the Boavista configuration against Gabriel's network files (no SUMO run needed).

These tests must fail, not skip, when a network file is missing: a skipped test once hid that the
real network no longer loaded.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import Counter

import pytest
import sumolib

from src.integration.build_signal_groups import (
    DETECTOR_LENGTH_M,
    OUTPUT_FILE,
    SAME_QUEUE_M,
    render_groups,
)
from src.integration.sumocfg import sumocfg_files
from src.model.config import (
    NetworkConfig,
    load_network_config,
    load_scenario_config,
    load_signal_groups,
)
from src.model.signal_groups import GroupPlan, build_plan
from src.model.types import SignalPhase


@pytest.fixture(scope="module")
def network() -> NetworkConfig:
    return load_network_config("boavista", load_scenario_config().networks_dir)


@pytest.fixture(scope="module")
def net(network: NetworkConfig) -> sumolib.net.Net:
    return sumolib.net.readNet(str(sumocfg_files(network.sumocfg, "net-file")[0]))


@pytest.fixture(scope="module")
def plans(network: NetworkConfig) -> list[GroupPlan]:
    """Controlled groups with the programs Gabriel's sumocfg loads."""
    signal_file = sumocfg_files(network.sumocfg, "additional-files")[1]
    programs = {
        logic.get("id"): tuple(
            SignalPhase(phase.get("state"), float(phase.get("duration")))
            for phase in logic.iter("phase")
        )
        for logic in ET.parse(signal_file).getroot().iter("tlLogic")
    }
    return [build_plan(group, programs) for group in network.groups]


def test_committed_signal_groups_match_the_network() -> None:
    assert OUTPUT_FILE.read_text(encoding="utf-8") == render_groups(), (
        "Gabriel's network changed: run `python -m src.integration.build_signal_groups`"
    )


def test_every_light_of_the_network_is_in_exactly_one_group() -> None:
    groups = load_signal_groups(OUTPUT_FILE)
    lights = Counter(light.tls_id for group in groups.values() for light in group.lights)
    assert len(groups) == 22
    assert len(lights) == 142
    assert set(lights.values()) == {1}


def test_the_groups_buses_cross_are_controlled(network: NetworkConfig) -> None:
    assert [group.group_id for group in network.groups] == [f"G{n}" for n in range(10, 23)]
    assert network.sumocfg.is_file()


def test_every_vehicle_phase_of_a_controlled_group_is_monitored(plans: list[GroupPlan]) -> None:
    for plan in plans:
        monitored = {approach.phase_index for approach in plan.group.approaches}
        assert monitored == plan.vehicle_phases, plan.group.group_id


def test_each_detector_ends_at_a_light_of_its_group_that_its_phase_serves(
    plans: list[GroupPlan], net: sumolib.net.Net
) -> None:
    for plan in plans:
        for approach in plan.group.approaches:
            for detector in approach.detectors:
                links = [
                    (c.getTLSID(), c.getTLLinkIndex())
                    for c in net.getLane(detector.lanes[-1]).getOutgoing()
                ]
                assert links, detector.detector_id
                assert {plan.link_phase[link] for link in links} == {approach.phase_index}


def test_detectors_follow_connected_car_lanes_up_to_the_previous_group(
    network: NetworkConfig, net: sumolib.net.Net
) -> None:
    group_of = {
        light.tls_id: group.group_id
        for group in load_signal_groups(OUTPUT_FILE).values()
        for light in group.lights
    }
    for group in network.groups:
        for approach in group.approaches:
            for detector in approach.detectors:
                lanes = [net.getLane(lane_id) for lane_id in detector.lanes]
                assert all(lane.allows("passenger") for lane in lanes)
                assert detector.length_m <= DETECTOR_LENGTH_M
                covered_m = sum(lane.getLength() for lane in lanes) - detector.start_m
                assert covered_m == pytest.approx(detector.length_m, abs=0.02)
                for lane, following in zip(lanes, lanes[1:]):
                    (link,) = [c for c in lane.getOutgoing() if c.getToLane() == following]
                    assert link.getDirection() != link.LINKDIR_TURN  # not into the other direction
                    assert group_of.get(link.getTLSID(), group.group_id) == group.group_id


def test_every_long_car_lane_that_a_light_can_stop_has_a_detector(
    plans: list[GroupPlan], net: sumolib.net.Net
) -> None:
    checked = 0
    for plan in plans:
        measured = {d.lanes[-1] for a in plan.group.approaches for d in a.detectors}
        for light in plan.group.lights:
            for lane, _, link_index in net.getTLS(light.tls_id).getConnections():
                can_stop = (light.tls_id, link_index) in plan.link_phase
                if can_stop and lane.allows("passenger") and lane.getLength() >= SAME_QUEUE_M:
                    assert lane.getID() in measured, (plan.group.group_id, light.tls_id)
                    checked += 1
    assert checked > 20


def test_the_short_detectors_are_the_known_ones(network: NetworkConfig) -> None:
    scenario = load_scenario_config()
    holds = {
        approach.approach_id: approach.capacity_veh(scenario.queue.vehicle_spacing_m)
        for group in network.groups
        for approach in group.approaches
    }
    threshold = scenario.conditional.queue_threshold_veh
    assert {name: veh for name, veh in holds.items() if veh < threshold} == {
        "G10_main_2": 7,
        "G16_main_1": 5,
        "G17_main_2": 5,
        "G20_main_1": 5,
        "G21_main_2": 5,
    }
