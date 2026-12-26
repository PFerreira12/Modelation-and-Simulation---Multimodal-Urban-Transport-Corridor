from pathlib import Path

import pytest

from analysis.detection import decisions
from experiments.run_detection import LIMITS, detection_command, plan


def test_peak_detection_design():
    jobs = list(plan())
    assert len(set(jobs)) == len(jobs) == 60
    assert set(LIMITS.values()) == {10, 15, 30}
    for job in jobs:
        label, policy, demand, seed = job
        assert policy in ("conditional", "bus_priority")
        assert demand == "peak" and 1 <= seed <= 10
        args = detection_command(Path("out"), *job)
        assert args[args.index("--label") + 1] == label
        assert args[-1] == f"detection.detection_eta_s={LIMITS[label]}"
        assert args.count("--set") == 2


@pytest.fixture
def events(tmp_path):
    (tmp_path / "policy_log.csv").write_text(
        "event,request_kind,bus_id,group_id,eta_s\n"
        "denied,early_green,b1,G1,15\n"
        "clipped,early_green,b1,G1,11\n"
        "ended,,b1,G1,\n"
        "recovery,,,G1,\n"
        "denied,early_green,b1,G2,10\n"
        "granted,extend_green,b2,G2,7\n"
    )
    return tmp_path


def test_later_grant_is_not_a_refused_passage(events):
    assert decisions(events, 15, 2) == dict(
        logged_passages=3, served_passages=2, refused_only=1,
        extensions=1, early_greens=1, mean_activation_eta_s=9,
    )


def test_reject_out_of_window_or_mismatched_activations(events):
    with pytest.raises(ValueError, match="ETA"):
        decisions(events, 10, 2)
    with pytest.raises(ValueError, match="Activation"):
        decisions(events, 15, 3)
