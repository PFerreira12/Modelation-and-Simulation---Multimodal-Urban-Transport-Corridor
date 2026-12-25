"""Tests for the reference timetable and the schedule-delay formula."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.model.config import REPO_ROOT
from src.model.timetable import END_CHECKPOINT, ReferenceTimetable, schedule_delay_s


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "timetable.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_reads_offsets_and_skips_comment_lines(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "# reference run, development only\nline_id,checkpoint,planned_offset_s\n"
        "L1,stop_A,50\nL1,END,230.5\n",
    )
    timetable = ReferenceTimetable.from_csv(path)
    assert timetable.planned_offset_s("L1", "stop_A") == 50.0
    assert timetable.planned_offset_s("L1", END_CHECKPOINT) == 230.5


def test_unknown_line_or_checkpoint_has_no_offset() -> None:
    timetable = ReferenceTimetable({("L1", "stop_A"): 50.0})
    assert timetable.planned_offset_s("L1", "stop_B") is None
    assert timetable.planned_offset_s("L2", "stop_A") is None
    assert ReferenceTimetable().planned_offset_s("L1", "stop_A") is None


@pytest.mark.parametrize(
    "body, message",
    [
        ("line,checkpoint,planned_offset_s\nL1,A,1\n", "expected columns"),
        ("line_id,checkpoint,planned_offset_s\nL1,A,-1\n", "negative"),
        ("line_id,checkpoint,planned_offset_s\nL1,A,1\nL1,A,2\n", "duplicate"),
    ],
)
def test_invalid_files_are_rejected(tmp_path: Path, body: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ReferenceTimetable.from_csv(_write(tmp_path, body))


def test_delay_is_actual_minus_planned_and_positive_when_late() -> None:
    assert schedule_delay_s(actual_s=160.0, planned_departure_s=100.0, planned_offset_s=50.0) == 10
    assert schedule_delay_s(actual_s=140.0, planned_departure_s=100.0, planned_offset_s=50.0) == -10


def test_delay_is_unknown_without_planned_offset() -> None:
    delay = schedule_delay_s(actual_s=160.0, planned_departure_s=100.0, planned_offset_s=None)
    assert delay is None


def test_repository_toy_timetable_loads() -> None:
    timetable = ReferenceTimetable.from_csv(REPO_ROOT / "config" / "timetables" / "toy_normal.csv")
    assert timetable.planned_offset_s("L1", END_CHECKPOINT) is not None
    assert timetable.planned_offset_s("M1", END_CHECKPOINT) is not None
