import json
from types import SimpleNamespace

import pandas as pd
import pytest
import yaml

from analysis.guide_audit import audit, expected
from experiments.run_baseline import command


def test_audit_uses_saved_configuration_and_signal_checks(tmp_path):
    job = ("default", "fixed", "peak", 1)
    module = SimpleNamespace(DEFAULT_OUT=tmp_path, plan=lambda: [job])
    path = tmp_path / "boavista/default/fixed_peak_1"
    path.mkdir(parents=True)
    identity = dict(zip(("label", "policy", "demand", "seed"), job))
    pd.DataFrame([dict(**identity, network="boavista", end_s=4500, sumo_version="1.28.0",
                       bus_trips=1, car_trips=1, signals_safe=True)]).to_csv(
        tmp_path / "summary.csv", index=False)
    cfg = dict(expected(("simulation.backend=libsumo",)),
               network=dict(warm_up_s=900, end_s=4500, step_length_s=.5,
                            sumo_version="1.28.0", files={}), run=dict(files={}))
    settings = path / "config_resolved.yaml"
    settings.write_text(yaml.safe_dump(cfg))
    meta = path / "run_meta.json"
    meta.write_text(json.dumps(dict(**identity, signal_audit={"conflicts": 0})))
    assert len(audit([(module, command)])) == 1
    changed = yaml.safe_load(settings.read_text())
    changed["safety"]["lockout_s"] = 0
    settings.write_text(yaml.safe_dump(changed))
    with pytest.raises(ValueError, match="Unexpected scenario"):
        audit([(module, command)])
    settings.write_text(yaml.safe_dump(cfg))
    meta.write_text(json.dumps(dict(**identity, signal_audit={"conflicts": 1})))
    with pytest.raises(ValueError, match="signal violation"):
        audit([(module, command)])
