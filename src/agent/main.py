"""Main deterministic control loop for the TweetGuardAI posting agent."""

import logging
import os
import sys

from dotenv import load_dotenv

from src.agent.browser_actor import SocialMediaActor
from src.agent.guardrails import groundedness_or_fallback
from src.agent.llm_formatter import LLMService
from src.agent.state_manager import ScheduleManager
from src.agent.tracer import ActionStatus, TraceEntry, Tracer

logger = logging.getLogger(__name__)


def _configure_logging() -> None:
    """Configure root logging format and level."""
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def _request_human_approval(final_text: str, row_id: str) -> bool:
    """Prompt an operator for approval when HITL_ENABLED=true."""
    print(f"\n[HITL] Row {row_id} ready to post:\n  {final_text}\n")
    answer = input("Approve posting this tweet? [y/N]: ").strip().lower()
    return answer in {"y", "yes"}


def run_pipeline() -> TraceEntry | None:
    """Execute one deterministic run of the posting agent control loop."""
    load_dotenv()

    csv_path = os.getenv("CSV_PATH", "data/schedule.csv")
    posted_ids_path = os.getenv("POSTED_IDS_PATH", "data/posted_ids.json")
    browser_state_path = os.getenv("BROWSER_STATE_PATH", "data/browser_state.json")
    traces_path = os.getenv("TRACES_PATH", "data/traces.jsonl")
    hitl_enabled = os.getenv("HITL_ENABLED", "false").strip().lower() == "true"

    schedule_manager = ScheduleManager(csv_path=csv_path, state_path=posted_ids_path)
    due_row = schedule_manager.get_due_post()

    if due_row is None:
        logger.info("No due unposted rows for today. Exiting cleanly.")
        return None

    row_id = due_row["row_id"]
    raw_text = due_row["raw_text"]
    logger.info("Processing due row_id=%s", row_id)

    llm_result = LLMService().format_post(raw_text=raw_text, row_id=row_id)
    llm_text = llm_result.tweet_text if llm_result is not None else None

    final_text, guardrail_passed, failure_reason = groundedness_or_fallback(
        due_row, llm_result
    )
    if not guardrail_passed:
        logger.warning(
            "Guardrail fallback triggered for row_id=%s (%s); using raw_text.",
            row_id,
            failure_reason,
        )

    tracer = Tracer(traces_path=traces_path)
    action_status: ActionStatus = "error"

    try:
        if hitl_enabled and not _request_human_approval(final_text, row_id):
            logger.info("Post rejected by human operator for row_id=%s.", row_id)
            action_status = "rejected_by_human"
            return None

        actor = SocialMediaActor(state_file=browser_state_path)
        actor.post_content(final_text)
        schedule_manager.mark_as_posted(row_id)
        action_status = "success"
        logger.info("Completed posting row_id=%s.", row_id)
    except Exception:
        action_status = "error"
        logger.exception("Posting failed for row_id=%s.", row_id)
        raise
    finally:
        entry = tracer.log(
            row_id=row_id,
            raw_text=raw_text,
            llm_text=llm_text,
            guardrail_passed=guardrail_passed,
            guardrail_failure_reason=failure_reason,
            final_posted_text=final_text,
            action_status=action_status,
        )

    return entry


def main() -> int:
    """CLI entry point."""
    _configure_logging()
    try:
        run_pipeline()
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    sys.exit(main())
