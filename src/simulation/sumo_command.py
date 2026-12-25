"""Build the SUMO command line for one run.

The same command is used by the Mesa bridge (through TraCI) and by the native verification
run, so the two can only differ by the presence of the Mesa layer.

Every output path is overridden here so that a run never writes into the network folder
(Gabriel's ``boavista.sumocfg``, for example, names its own output files).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from src.integration.sumocfg import sumocfg_files
from src.model.config import NetworkConfig

TRIPINFO_FILE = "tripinfo.xml"
SUMMARY_FILE = "summary.xml"
STATISTICS_FILE = "statistics.xml"
DETECTORS_ADDITIONAL_FILE = "detectors.add.xml"
DETECTORS_OUTPUT_FILE = "detectors.xml"


def build_sumo_command(
    network: NetworkConfig,
    *,
    demand: str,
    seed: int,
    out_dir: Path,
    sumo_binary: str,
    end_s: float,
    extra_additional_files: Sequence[Path] = (),
) -> list[str]:
    """Return the SUMO command line for one run.

    Args:
        network: Network ID contract (sumocfg, route file pattern, step length).
        demand: Demand level name, used to pick the route file.
        seed: Run seed, passed to SUMO's random number generator.
        out_dir: Folder for SUMO's output files.
        sumo_binary: Name or path of the headless SUMO executable.
        end_s: Simulation horizon (s).
        extra_additional_files: Additional files to load besides those in the sumocfg (for
            example the generated detector file). The sumocfg's own list is kept, because the
            command-line option replaces it.

    Returns:
        The command as a list of arguments, binary first.

    Raises:
        FileNotFoundError: If the route file for this demand and seed does not exist.
    """
    route_file = network.route_file(demand, seed)
    if not route_file.is_file():
        raise FileNotFoundError(
            f"Route file not found for demand={demand!r}, seed={seed}: {route_file}"
        )
    out_dir = out_dir.resolve()
    additional: list[str] = []
    if extra_additional_files:
        files = [*sumocfg_files(network.sumocfg, "additional-files"), *extra_additional_files]
        additional = ["--additional-files", ",".join(str(path) for path in files)]
    return [
        sumo_binary,
        "-c", str(network.sumocfg),
        "--route-files", str(route_file),
        "--seed", str(seed),
        "--step-length", str(network.step_length_s),
        "--end", str(end_s),
        "--tripinfo-output", str(out_dir / TRIPINFO_FILE),
        "--summary-output", str(out_dir / SUMMARY_FILE),
        "--statistic-output", str(out_dir / STATISTICS_FILE),
        "--no-step-log", "true",
        *additional,
    ]  # fmt: skip
