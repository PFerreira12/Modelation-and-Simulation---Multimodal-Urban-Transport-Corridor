"""Reference timetable used to measure bus schedule delay.

The file format is fixed now; real values come later (decision D2 in claude/DECISIONS.md:
the team will measure average running times per line and stop). CSV columns:

- ``line_id``: SUMO line ID (vehicle attribute ``line``).
- ``checkpoint``: a SUMO bus stop ID, or ``END`` for the moment the bus leaves the network.
- ``planned_offset_s``: planned time from the bus's scheduled departure to the checkpoint (s).
  At a stop this is the planned arrival.

Lines starting with ``#`` are comments. Schedule delay at a checkpoint is
``actual_time - (scheduled_departure + planned_offset)``; positive means late.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

END_CHECKPOINT = "END"
_COLUMNS = ("line_id", "checkpoint", "planned_offset_s")


@dataclass(frozen=True)
class ReferenceTimetable:
    """Planned offsets per ``(line_id, checkpoint)``; empty if no reference is available.

    Attributes:
        offsets_s: Planned time from scheduled departure to each checkpoint (s).
    """

    offsets_s: dict[tuple[str, str], float] = field(default_factory=dict)

    @classmethod
    def from_csv(cls, path: Path) -> ReferenceTimetable:
        """Read a timetable file.

        Args:
            path: CSV file with the columns described in the module docstring.

        Returns:
            The timetable.

        Raises:
            ValueError: If a column is missing, an offset is negative, or a checkpoint repeats.
        """
        with path.open(encoding="utf-8", newline="") as handle:
            rows = csv.DictReader(line for line in handle if not line.lstrip().startswith("#"))
            if rows.fieldnames is None or set(_COLUMNS) - set(rows.fieldnames):
                raise ValueError(f"{path}: expected columns {_COLUMNS}, got {rows.fieldnames}.")
            offsets: dict[tuple[str, str], float] = {}
            for row in rows:
                key = (row["line_id"], row["checkpoint"])
                offset = float(row["planned_offset_s"])
                if offset < 0:
                    raise ValueError(f"{path}: negative planned_offset_s for {key}.")
                if key in offsets:
                    raise ValueError(f"{path}: duplicate checkpoint {key}.")
                offsets[key] = offset
        return cls(offsets)

    def planned_offset_s(self, line_id: str, checkpoint: str) -> float | None:
        """Return the planned offset for a checkpoint, or ``None`` if it is not in the file.

        Args:
            line_id: SUMO line ID.
            checkpoint: Bus stop ID or ``END_CHECKPOINT``.

        Returns:
            Planned time from scheduled departure to the checkpoint (s), or ``None``.
        """
        return self.offsets_s.get((line_id, checkpoint))


def schedule_delay_s(
    actual_s: float, planned_departure_s: float, planned_offset_s: float | None
) -> float | None:
    """Return the schedule delay at a checkpoint.

    Args:
        actual_s: Actual time at the checkpoint (s).
        planned_departure_s: Scheduled departure of the bus (s).
        planned_offset_s: Planned time from departure to the checkpoint (s), or ``None``.

    Returns:
        Delay in seconds (positive means late), or ``None`` without a planned offset.
    """
    if planned_offset_s is None:
        return None
    return actual_s - (planned_departure_s + planned_offset_s)
