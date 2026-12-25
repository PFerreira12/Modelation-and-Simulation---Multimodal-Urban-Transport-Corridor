"""Checks of the provisional Boavista config and the interim demand (no SUMO binary needed)."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.model.config import load_network_config, load_scenario_config
from src.simulation.interim_demand import GABRIEL_SUMO_DIR, build_route_file

pytestmark = pytest.mark.skipif(
    not (GABRIEL_SUMO_DIR / "boavista.net.xml").is_file(),
    reason="Gabriel's Boavista network is not in the repository.",
)


def _without_carriage_returns(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r", "")


def test_interim_generator_reproduces_gabriels_shipped_routes(tmp_path: Path) -> None:
    pytest.importorskip("sumolib", reason="sumolib is not installed.")
    before = sorted(p.name for p in GABRIEL_SUMO_DIR.iterdir())
    generated = build_route_file(0.6, tmp_path / "normal.rou.xml")  # 0.6 = Gabriel's shipped scale
    assert _without_carriage_returns(generated) == _without_carriage_returns(
        GABRIEL_SUMO_DIR / "boavista.rou.xml"
    )
    assert sorted(p.name for p in GABRIEL_SUMO_DIR.iterdir()) == before  # nothing written there


def test_boavista_config_ids_exist_in_the_network() -> None:
    sumolib = pytest.importorskip("sumolib", reason="sumolib is not installed.")
    network = load_network_config("boavista", load_scenario_config().networks_dir)
    net = sumolib.net.readNet(str(GABRIEL_SUMO_DIR / "boavista.net.xml"), withPrograms=True)
    tls_ids = {tls.getID() for tls in net.getTrafficLights()}
    assert set(network.controlled_tls) <= tls_ids
    for approach in network.approaches:
        assert approach.tls_id in network.controlled_tls
        for lane in approach.lanes:
            net.getLane(lane)  # raises if the lane does not exist
    assert network.buses.timetable_pattern is None  # D2: planned times still pending
