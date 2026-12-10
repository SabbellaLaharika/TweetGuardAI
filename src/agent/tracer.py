"""Structured JSONL execution trace logger."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel

ActionStatus = Literal["success", "error", "rejected_by_human"]


class TraceEntry(BaseModel):
    """Schema for a single line in data/traces.jsonl."""

    timestamp: str
    row_id: str
    raw_text: str
    llm_text: Optional[str] = None
    guardrail_passed: bool
    guardrail_failure_reason: Optional[str] = None
    final_posted_text: str
    action_status: ActionStatus


class Tracer:
    """Appends structured JSONL trace records for every control-loop execution."""

    def __init__(self, traces_path: Optional[str] = None) -> None:
        self.traces_path = Path(
            traces_path or os.getenv("TRACES_PATH", "data/traces.jsonl")
        )

    def log(
        self,
        *,
        row_id: str,
        raw_text: str,
        llm_text: Optional[str],
        guardrail_passed: bool,
        guardrail_failure_reason: Optional[str],
        final_posted_text: str,
        action_status: ActionStatus,
        timestamp: Optional[str] = None,
    ) -> TraceEntry:
        """Validate and append a single trace entry to the JSONL log file."""
        entry = TraceEntry(
            timestamp=timestamp or datetime.now(timezone.utc).isoformat(),
            row_id=row_id,
            raw_text=raw_text,
            llm_text=llm_text,
            guardrail_passed=guardrail_passed,
            guardrail_failure_reason=guardrail_failure_reason,
            final_posted_text=final_posted_text,
            action_status=action_status,
        )

        self.traces_path.parent.mkdir(parents=True, exist_ok=True)
        with self.traces_path.open("a", encoding="utf-8") as fh:
            fh.write(entry.model_dump_json() + "\n")

        return entry
