"""Unit tests for LLMService and FormattedPost Pydantic validation."""

import json

import httpx

from src.agent.llm_formatter import FormattedPost, LLMService


def test_llm_service_parses_openai_response(monkeypatch) -> None:
    def fake_post(self, url, headers=None, json=None):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"tweet_text": "Formatted tweet!", "source_row_id": "row-001"}'
                        }
                    }
                ]
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    service = LLMService(base_url="http://mock-llm:9000/v1", api_key="test-key")
    result = service.format_post("Original text", "row-001")

    assert isinstance(result, FormattedPost)
    assert result.tweet_text == "Formatted tweet!"
    assert result.source_row_id == "row-001"


def test_llm_service_parses_direct_json_payload(monkeypatch) -> None:
    def fake_post(self, url, headers=None, json=None):
        return httpx.Response(
            200,
            json={"tweet_text": "Direct mock!", "source_row_id": "row-002"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    service = LLMService(base_url="http://mock-llm:9000/v1", api_key="test-key")
    result = service.format_post("Original text", "row-002")

    assert isinstance(result, FormattedPost)
    assert result.tweet_text == "Direct mock!"


def test_llm_service_returns_none_on_invalid_json_or_mismatch(monkeypatch) -> None:
    # Case 1: invalid JSON string in content
    def bad_json_post(self, url, headers=None, json=None):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "not valid json"}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", bad_json_post)
    service = LLMService(base_url="http://mock-llm:9000/v1", api_key="test-key")
    assert service.format_post("Original", "row-001") is None

    # Case 2: source_row_id mismatch
    def mismatch_post(self, url, headers=None, json=None):
        return httpx.Response(
            200,
            json={"tweet_text": "Wrong ID", "source_row_id": "row-999"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", mismatch_post)
    assert service.format_post("Original", "row-001") is None

    # Case 3: HTTP 500
    def error_post(self, url, headers=None, json=None):
        return httpx.Response(
            500,
            json={"error": "server error"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", error_post)
    assert service.format_post("Original", "row-001") is None


def test_llm_service_sends_temperature_zero(monkeypatch) -> None:
    captured = {}

    def capture_post(self, url, headers=None, json=None):
        captured["payload"] = json
        return httpx.Response(
            200,
            json={"tweet_text": "Ok", "source_row_id": "row-1"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", capture_post)
    LLMService(base_url="http://mock-llm:9000/v1").format_post("Raw", "row-1")
    assert captured["payload"]["temperature"] == 0
    assert json.loads(captured["payload"]["messages"][1]["content"])["source_row_id"] == "row-1"
