"""Unit tests for deterministic guardrails and fallback logic."""

from src.agent.guardrails import GuardrailChain, groundedness_or_fallback
from src.agent.llm_formatter import FormattedPost


def test_guardrails_pass_valid_post() -> None:
    chain = GuardrailChain()
    passed, reason = chain.validate(
        "Announcing our new AI safety research",
        "Announcing our new AI safety research — deterministic guardrails!",
    )
    assert passed is True
    assert reason is None


def test_guardrail_length_exceeded_falls_back() -> None:
    raw = "Short original post"
    long_llm = "x" * 281
    payload = FormattedPost(tweet_text=long_llm, source_row_id="row-1")

    final_text, passed, reason = groundedness_or_fallback(
        {"row_id": "row-1", "raw_text": raw},
        payload,
    )
    assert passed is False
    assert reason is not None and "Length" in reason
    assert final_text == raw


def test_guardrail_banned_words_case_insensitive() -> None:
    raw = "Try our automated tool today"
    for bad_word in ("Guarantee", "INVESTMENT", "guarantee"):
        payload = FormattedPost(
            tweet_text=f"We {bad_word} great results!",
            source_row_id="row-1",
        )
        final_text, passed, reason = groundedness_or_fallback(
            {"row_id": "row-1", "raw_text": raw},
            payload,
        )
        assert passed is False
        assert reason is not None and "Banned word" in reason
        assert final_text == raw


def test_guardrail_groundedness_blocks_hallucinated_mention() -> None:
    raw = "Traces log every decision for full auditability"
    payload = FormattedPost(
        tweet_text="Traces log every decision — follow @fake_user now",
        source_row_id="row-1",
    )
    final_text, passed, reason = groundedness_or_fallback(
        {"row_id": "row-1", "raw_text": raw},
        payload,
    )
    assert passed is False
    assert reason is not None and "Groundedness" in reason
    assert final_text == raw


def test_guardrail_groundedness_blocks_hallucinated_url() -> None:
    raw = "Playwright saves session state"
    payload = FormattedPost(
        tweet_text="Playwright saves session state http://malicious.example/phish",
        source_row_id="row-1",
    )
    final_text, passed, reason = groundedness_or_fallback(
        {"row_id": "row-1", "raw_text": raw},
        payload,
    )
    assert passed is False
    assert reason is not None and "Groundedness" in reason
    assert final_text == raw


def test_guardrail_groundedness_allows_source_entities() -> None:
    raw = "Check @OpenAI docs at https://platform.openai.com/docs"
    payload = FormattedPost(
        tweet_text="Read the @OpenAI docs: https://platform.openai.com/docs",
        source_row_id="row-1",
    )
    final_text, passed, reason = groundedness_or_fallback(
        {"row_id": "row-1", "raw_text": raw},
        payload,
    )
    assert passed is True
    assert reason is None
    assert final_text == payload.tweet_text


def test_none_llm_payload_triggers_schema_fallback() -> None:
    raw = "Fallback to raw text on schema error"
    final_text, passed, reason = groundedness_or_fallback(
        {"row_id": "row-1", "raw_text": raw},
        None,
    )
    assert passed is False
    assert reason is not None and "Schema error" in reason
    assert final_text == raw
