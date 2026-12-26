"""Where a run writes its results, and the settings it saves there.

Results go to ``<results>/<network>/<label>/<policy>_<demand>_<seed>/``. A label holds one setup:
every run saves its complete settings in ``config_resolved.yaml``, and a run with other settings
stops before it writes anything. Results of different setups can therefore neither overwrite each
other nor be mixed by accident.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

from src.integration.sumocfg import sumocfg_files
from src.model.config import (
    ConfigError,
    NetworkConfig,
    ScenarioConfig,
    repo_path,
    scenario_settings,
)
from src.simulation.build_demand import fingerprint

CONFIG_FILE = "config_resolved.yaml"
DEFAULT_LABEL = "default"
# Settings that only say how SUMO is started. They do not change results, so they are not part of
# a setup and need no label of their own.
STARTUP_SETTINGS = ("simulation.backend", "simulation.sumo_binary")


def resolved_config(
    scenario: ScenarioConfig,
    network: NetworkConfig,
    *,
    sumo_version: str,
    run: dict[str, Any],
    run_files: Iterable[Path],
) -> dict[str, Any]:
    """Collect everything that defines one run.

    The first sections have the layout of ``scenarios.yaml``, so the saved file also works with
    ``--config``.

    Args:
        scenario: Scenario settings, with any change already applied.
        network: Network of the run, with the horizon that is really used.
        sumo_version: Version of SUMO used.
        run: What changes from run to run: policy, demand and seed.
        run_files: Input files of this demand level and seed (routes, timetable).

    Returns:
        Section name -> settings.
    """
    network_files = [
        network.sumocfg,
        *sumocfg_files(network.sumocfg, "net-file"),
        *sumocfg_files(network.sumocfg, "additional-files"),
        *([network.signals_file] if network.signals_file else []),
    ]
    return {
        **scenario_settings(scenario),
        "network": {
            "name": network.name,
            "step_length_s": network.step_length_s,
            "end_s": network.end_s,
            "warm_up_s": network.warm_up_s,
            "controlled_groups": [group.group_id for group in network.groups],
            "bus_vtypes": {vtype: kind.value for vtype, kind in network.buses.vtypes.items()},
            "sumo_version": sumo_version,
            "files": _fingerprints(network_files),
        },
        "run": {**run, "files": _fingerprints(run_files)},
    }


def write_config(run_dir: Path, config: dict[str, Any]) -> None:
    """Save the settings of a run in its folder."""
    text = yaml.safe_dump(config, sort_keys=False, allow_unicode=True)
    header = "# Settings of this run. The codes after the file names change when a file changes.\n"
    # Written aside first: a run that starts at the same time must never read half a file.
    unfinished = run_dir / f"{CONFIG_FILE}.tmp"
    unfinished.write_text(header + text, encoding="utf-8")
    unfinished.replace(run_dir / CONFIG_FILE)


def check_label(label_dir: Path, config: dict[str, Any]) -> None:
    """Stop if a label already holds runs of another setup.

    The ``simulation`` section is not compared: it says how SUMO is started and where files are,
    and the network files themselves are compared by content. The demand files are compared between
    runs of the same demand level and seed.

    Args:
        label_dir: Folder of the label.
        config: Settings of the run about to start.

    Raises:
        ConfigError: If an existing run has other settings; the message lists the differences.
    """
    for path in sorted(label_dir.glob(f"*/{CONFIG_FILE}")):
        existing = yaml.safe_load(path.read_text(encoding="utf-8"))
        same_traffic = all(existing["run"][key] == config["run"][key] for key in ("demand", "seed"))
        differences = [
            line
            for section in config
            if section != "simulation" and (section != "run" or same_traffic)
            for line in _differences(existing[section], config[section], section)
            if not line.startswith("run.policy:")
        ]
        if differences:
            raise ConfigError(
                f"{label_dir} already has runs with other settings, for example {path.parent.name}"
                " (there -> now):\n  "
                + "\n  ".join(differences)
                + "\nGive this setup its own name with --label NAME, or delete the old folder if "
                "you no longer need it."
            )


def _differences(old: Any, new: Any, name: str) -> list[str]:
    if isinstance(old, dict) and isinstance(new, dict):
        keys = dict.fromkeys([*old, *new])
        return [
            line
            for key in keys
            for line in _differences(old.get(key), new.get(key), f"{name}.{key}")
        ]
    return [] if old == new else [f"{name}: {old} -> {new}"]


def _fingerprints(files: Iterable[Path]) -> dict[str, str]:
    return {repo_path(path): fingerprint([path]) for path in files}
