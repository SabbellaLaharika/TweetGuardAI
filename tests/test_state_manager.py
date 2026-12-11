"""Unit tests for ScheduleManager and select_due_row."""

import json
import logging
from pathlib import Path

from src.agent.state_manager import ScheduleManager, select_due_row


def test_select_due_row_filters_today_and_excludes_posted(tmp_path: Path) -> None:
    csv_path = tmp_path / "schedule.csv"
    csv_path.write_text(
        "date,tweet_text,row_id\n"
        "2026-10-15,Already posted today,row-001\n"
        "2026-10-15,Due today second,row-002\n"
        "2026-10-16,Due tomorrow,row-003\n",
        encoding="utf-8",
    )

    row = select_due_row(csv_path, today="2026-10-15", posted_ids={"row-001"})
    assert row is not None
    assert row["row_id"] == "row-002"
    assert row["raw_text"] == "Due today second"


def test_select_due_row_supports_post_date_and_raw_text_aliases(tmp_path: Path) -> None:
    csv_path = tmp_path / "schedule.csv"
    csv_path.write_text(
        "row_id,post_date,raw_text\n"
        "r-10,2026-10-15,Hello from alias schema\n"
        "r-11,2026-10-16,Tomorrow row\n",
        encoding="utf-8",
    )

    row = select_due_row(csv_path, today="2026-10-15", posted_ids=set())
    assert row == {
        "row_id": "r-10",
        "date": "2026-10-15",
        "raw_text": "Hello from alias schema",
    }


def test_multiple_due_rows_logs_warning_and_returns_first(
    tmp_path: Path,
    caplog,
) -> None:
    csv_path = tmp_path / "schedule.csv"
    csv_path.write_text(
        "date,tweet_text,row_id\n"
        "2026-10-15,First due post,row-a\n"
        "2026-10-15,Second due post,row-b\n",
        encoding="utf-8",
    )

    with caplog.at_level(logging.WARNING):
        row = select_due_row(csv_path, today="2026-10-15", posted_ids=set())

    assert row is not None
    assert row["row_id"] == "row-a"
    assert "Multiple rows (2) due" in caplog.text


def test_schedule_manager_mark_as_posted_persists_without_duplicates(tmp_path: Path) -> None:
    csv_path = tmp_path / "schedule.csv"
    state_path = tmp_path / "posted_ids.json"
    csv_path.write_text(
        "date,tweet_text,row_id\n2026-10-15,Hello world,row-001\n",
        encoding="utf-8",
    )
    state_path.write_text("[]", encoding="utf-8")

    manager = ScheduleManager(str(csv_path), str(state_path))
    assert manager.get_due_post(today="2026-10-15") is not None

    manager.mark_as_posted("row-001")
    manager.mark_as_posted("row-001")

    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved == ["row-001"]
    assert manager.get_due_post(today="2026-10-15") is None
