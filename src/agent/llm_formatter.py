"""LLM formatting service with strict Pydantic output validation."""

import json
import logging
import os
from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Rewrite for social media. Preserve all original facts. "
    "Do not add new information, URLs, or @mentions not in original. "
    "Max 280 chars. "
    'Respond ONLY with a valid JSON object matching: '
    '{"tweet_text": "<formatted text>", "source_row_id": "<matching row_id>"}.'
)


class FormattedPost(BaseModel):
    """Strict schema for LLM-formatted social media posts."""

    tweet_text: str = Field(..., description="The formatted post text, max 280 chars.")
    source_row_id: str = Field(..., description="The ID of the row this text belongs to.")


class LLMService:
    """Client for formatting raw schedule text via an OpenAI-compatible LLM endpoint."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = (
            base_url or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
        ).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
        self.model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
        self.timeout = timeout

    def _extract_payload(self, response_json: Any) -> dict[str, Any]:
        """Extract the JSON object from an OpenAI-compatible or direct mock response."""
        if not isinstance(response_json, dict):
            raise ValueError(f"Expected JSON object from LLM, got {type(response_json).__name__}")

        # Direct mock payload support: {"tweet_text": ..., "source_row_id": ...}
        if "tweet_text" in response_json and "source_row_id" in response_json:
            return response_json

        # Standard OpenAI Chat Completions envelope
        choices = response_json.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ValueError("LLM response missing 'choices' list.")

        message = choices[0].get("message", {})
        content = message.get("content")
        if isinstance(content, dict):
            return content
        if not isinstance(content, str) or not content.strip():
            raise ValueError("LLM response message content is empty or not a string.")

        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("Parsed LLM content is not a JSON object.")
        return parsed

    def format_post(self, raw_text: str, row_id: str) -> Optional[FormattedPost]:
        """Format raw_text using the configured LLM and parse into FormattedPost.

        Returns FormattedPost on success, or None on any HTTP, JSON, or schema error.
        """
        endpoint = f"{self.base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps({"source_row_id": row_id, "raw_text": raw_text}),
                },
            ],
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                response.raise_for_status()
                response_json = response.json()

            extracted = self._extract_payload(response_json)
            formatted = FormattedPost.model_validate(extracted)
            if formatted.source_row_id != row_id:
                logger.warning(
                    "LLM source_row_id mismatch: expected %r, got %r",
                    row_id,
                    formatted.source_row_id,
                )
                return None
            return formatted
        except (httpx.HTTPError, ValueError, json.JSONDecodeError, ValidationError, KeyError) as exc:
            logger.warning("LLM formatting failed for row_id=%s: %s", row_id, exc)
            return None
