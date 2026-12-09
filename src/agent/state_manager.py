"""Deterministic CSV schedule ingestion, date filtering, and deduplication state."""

from datetime import date, datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Iterable, Optional

import pandas as pd

logger = logging.getLogger(__name__)


def _normalize_today(today: date | datetime | str | None) -> str:
    """Convert a date, datetime, or string into a YYYY-MM-DD string."""
    if today is None:
        return datetime.now(timezone.utc).date().isoformat()
    if isinstance(today, datetime):
        return today.date().isoformat()
    if isinstance(today, date):
        return today.isoformat()
    return str(today).strip()


def _resolve_columns(df: pd.DataFrame) -> tuple[str, str]:
    """Resolve date and text column names across supported CSV schemas."""
    cols = set(df.columns)
    if "row_id" not in cols:
        raise ValueError("CSV schedule must contain a 'row_id' column.")

    if "date" in cols:
        date_col = "date"
    elif "post_date" in cols:
        date_col = "post_date"
    else:
        raise ValueError("CSV schedule must contain a 'date' or 'post_date' column.")

    if "tweet_text" in cols:
        text_col = "tweet_text"
    elif "raw_text" in cols:
        text_col = "raw_text"
    else:
        raise ValueError("CSV schedule must contain a 'tweet_text' or 'raw_text' column.")

    return date_col, text_col


def select_due_row(
    csv_path: str | Path,
    today: date | datetime | str | None,
    posted_ids: Iterable[str],
) -> Optional[dict[str, Any]]:
    """Select the single due unposted row for today from the schedule CSV.

    Enforces a strict cap of one post per day. If multiple unposted rows match
    today's date, logs a WARNING and returns only the first matching row.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Schedule CSV not found at: {path}")

    df = pd.read_csv(path, dtype=str).fillna("")
    if df.empty:
        return None

    date_col, text_col = _resolve_columns(df)
    today_str = _normalize_today(today)
    posted_set = {str(item).strip() for item in posted_ids}

    row_ids = df["row_id"].astype(str).str.strip()
    dates = df[date_col].astype(str).str.strip()

    due_df = df[(dates == today_str) & (~row_ids.isin(posted_set))]
    if due_df.empty:
        return None

    if len(due_df) > 1:
        skipped_ids = due_df["row_id"].iloc[1:].astype(str).str.strip().tolist()
        logger.warning(
            "Multiple rows (%d) due on %s; processing first (%s) and deferring: %s",
            len(due_df),
            today_str,
            str(due_df.iloc[0]["row_id"]).strip(),
            skipped_ids,
        )

    selected = due_df.iloc[0]
    return {
        "row_id": str(selected["row_id"]).strip(),
        "date": today_str,
        "raw_text": str(selected[text_col]),
    }


class ScheduleManager:
    """Manages reading scheduled posts and persisting posted row IDs."""

    def __init__(self, csv_path: str, state_path: str) -> None:
        self.csv_path = Path(csv_path)
        self.state_path = Path(state_path)

    def _load_state(self) -> set[str]:
        """Load already-posted row IDs from the JSON state file."""
        if not self.state_path.exists():
            return set()

        content = self.state_path.read_text(encoding="utf-8").strip()
        if not content:
            return set()

        data = json.loads(content)
        if not isinstance(data, list):
            raise ValueError(f"Expected JSON array in {self.state_path}, got {type(data).__name__}")
        return {str(item).strip() for item in data}

    def get_due_post(
        self,
        today: date | datetime | str | None = None,
    ) -> Optional[dict[str, Any]]:
        """Return the next due unposted row for today, or None if nothing is due."""
        posted_ids = self._load_state()
        return select_due_row(self.csv_path, today=today, posted_ids=posted_ids)

    def mark_as_posted(self, row_id: str) -> None:
        """Append row_id to posted_ids.json if not already recorded."""
        normalized_id = str(row_id).strip()
        if not normalized_id:
            raise ValueError("row_id must be a non-empty string.")

        existing_list: list[str] = []
        if self.state_path.exists():
            content = self.state_path.read_text(encoding="utf-8").strip()
            if content:
                loaded = json.loads(content)
                if not isinstance(loaded, list):
                    raise ValueError(
                        f"Expected JSON array in {self.state_path}, got {type(loaded).__name__}"
                    )
                existing_list = [str(item).strip() for item in loaded]

        if normalized_id not in existing_list:
            existing_list.append(normalized_id)

        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(
            json.dumps(existing_list, indent=2) + "\n",
            encoding="utf-8",
        )
