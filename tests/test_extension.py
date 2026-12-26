from pathlib import Path

import pytest

from analysis.extension import interventions
from experiments.run_extension import LIMITS, POLICIES, extension_command, plan


def test_extension_design():
    jobs = list(plan())
    assert len(set(jobs)) == len(jobs) == 60
    assert set(LIMITS.values()) == {5, 15, 20}
    assert set(POLICIES) == {"bus_priority", "conditional"}
    for job in jobs:
        label, policy, demand, seed = job
        assert demand == "peak" and 1 <= seed <= 10
        args = extension_command(Path("out"), *job)
        assert args[args.index("--label") + 1] == label
        assert args[-1] == f"safety.max_extension_s={LIMITS[label]}"
        assert args.count("--set") == 2


@pytest.fixture
def events(tmp_path):
    (tmp_path / "policy_log.csv").write_text(
        "event,request_kind,extension_s\n"
        "granted,extend_green,5\n"
        "denied,extend_green,0\n"
        "clipped,early_green,-12\n"
        "granted,early_green,-3\n"
        "recovery,,8\n"
        "recovery,,-1\n"
    )
    return tmp_path


def test_extensions_exclude_recovery_and_early_green(events):
    assert interventions(events, 10, 3) == dict(
        extensions=1, early_greens=2, extended_s=5,
        recovery_extensions=1, recovery_extended_s=8,
    )


def test_reject_excess_or_mismatched_counts(events):
    with pytest.raises(ValueError, match="Invalid extension"):
        interventions(events, 5, 3)
    with pytest.raises(ValueError, match="Priority count"):
        interventions(events, 10, 4)
