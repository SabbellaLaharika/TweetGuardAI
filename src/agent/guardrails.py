"""Deterministic guardrails for validating LLM-formatted tweet outputs."""

import re
from typing import Any, Optional

MAX_TWEET_LENGTH = 280
BANNED_WORDS = ("guarantee", "investment")
_URL_PATTERN = re.compile(r"https?://\S+", re.IGNORECASE)
_MENTION_PATTERN = re.compile(r"@\w+")


def _extract_entities(text: str) -> set[str]:
    """Extract normalized URLs and @mentions from text."""
    urls = {u.rstrip(".,;:!?)\"'").lower() for u in _URL_PATTERN.findall(text)}
    mentions = {m.lower() for m in _MENTION_PATTERN.findall(text)}
    return urls | mentions


class GuardrailChain:
    """Runs deterministic safety and groundedness checks on LLM output."""

    def __init__(
        self,
        max_length: int = MAX_TWEET_LENGTH,
        banned_words: tuple[str, ...] = BANNED_WORDS,
    ) -> None:
        self.max_length = max_length
        self.banned_words = banned_words

    def validate(self, original_text: str, llm_text: str) -> tuple[bool, Optional[str]]:
        """Validate llm_text against length, banned-word, and groundedness rules.

        Returns (True, None) if all checks pass, or (False, reason) on first failure.
        """
        if len(llm_text) > self.max_length:
            return (
                False,
                f"Length guardrail failed: {len(llm_text)} chars > {self.max_length} limit.",
            )

        lowered = llm_text.lower()
        for word in self.banned_words:
            if word in lowered:
                return (
                    False,
                    f"Banned word guardrail failed: '{word}' found in LLM output.",
                )

        original_entities = _extract_entities(original_text)
        llm_entities = _extract_entities(llm_text)
        introduced = sorted(llm_entities - original_entities)
        if introduced:
            return (
                False,
                f"Groundedness guardrail failed: LLM introduced entities not in source: {introduced}",
            )

        return True, None


def groundedness_or_fallback(
    source_row: dict[str, Any],
    llm_payload: Any,
) -> tuple[str, bool, Optional[str]]:
    """Validate LLM payload through GuardrailChain or fall back to raw_text.

    Returns (final_text, guardrail_passed, failure_reason).
    """
    raw_text = str(source_row.get("raw_text") or source_row.get("tweet_text") or "")

    if llm_payload is None:
        return (
            raw_text,
            False,
            "Schema error: LLM returned invalid/unparseable response.",
        )

    if hasattr(llm_payload, "tweet_text"):
        llm_text = str(llm_payload.tweet_text)
    elif isinstance(llm_payload, dict) and "tweet_text" in llm_payload:
        llm_text = str(llm_payload["tweet_text"])
    else:
        llm_text = str(llm_payload)

    passed, reason = GuardrailChain().validate(raw_text, llm_text)
    if passed:
        return llm_text, True, None

    return raw_text, False, reason
