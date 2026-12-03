"""OpenRouter error type and assistant-text helpers.

``chat_completion`` and the completion check both need ``OpenRouterError``
and the text readers. They live here so those two modules do not import
each other.
"""

from __future__ import annotations

import json
import re
from typing import Any

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINK_OPEN_RE = re.compile(r"<think>.*\Z", re.DOTALL | re.IGNORECASE)


class OpenRouterError(RuntimeError):
    """Transport or API failure talking to OpenRouter."""

    def __init__(self, message: str, *, status: int | None = None, body: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.body = body


def extract_message_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise OpenRouterError("OpenRouter response choices are missing")
    first_choice = choices[0]
    if not isinstance(first_choice, dict):
        raise OpenRouterError("OpenRouter response choice has invalid shape")
    message = first_choice.get("message")
    if not isinstance(message, dict):
        raise OpenRouterError("OpenRouter response message is missing")
    text = _content_to_text(message.get("content"))
    if text.strip():
        return text
    # Reasoning models sometimes leave ``content`` empty and put the answer
    # in ``reasoning`` / ``reasoning_content``.
    for key in ("reasoning", "reasoning_content"):
        extra = _content_to_text(message.get(key))
        if extra.strip():
            return extra
    return text


def _content_to_text(content: Any) -> str:
    if isinstance(content, list):
        text_parts: list[str] = []
        for item in content:
            if isinstance(item, str) and item:
                text_parts.append(item)
                continue
            if not isinstance(item, dict):
                continue
            typ = str(item.get("type") or "text")
            if typ in {"text", "output_text", "input_text"}:
                value = item.get("text")
                if value:
                    text_parts.append(str(value))
        return "\n".join(text_parts)
    return str(content or "")


def strip_reasoning_blocks(text: str) -> str:
    """Drop ``<think>…</think>`` blocks some hybrid models put in ``content``.

    An unterminated ``<think>`` (the answer was cut off mid-thought) is
    dropped to the end so the remainder cannot pass as the answer.
    """
    cleaned = _THINK_BLOCK_RE.sub("", text or "")
    cleaned = _THINK_OPEN_RE.sub("", cleaned)
    return cleaned.strip()


def strip_code_fences(text: str) -> str:
    return strip_reasoning_blocks(text).removeprefix("```json").removeprefix("```").removesuffix("```").strip()


def escape_raw_controls_in_json_strings(text: str) -> str:
    """Escape raw newlines / tabs that models leave inside JSON strings."""
    out: list[str] = []
    in_string = False
    escaped = False
    for ch in text:
        if not in_string:
            if ch == '"':
                in_string = True
            out.append(ch)
            continue
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            continue
        if ch == '"':
            in_string = False
            out.append(ch)
            continue
        if ch == "\n":
            out.append("\\n")
            continue
        if ch == "\r":
            out.append("\\r")
            continue
        if ch == "\t":
            out.append("\\t")
            continue
        if ord(ch) < 32:
            out.append(f"\\u{ord(ch):04x}")
            continue
        out.append(ch)
    return "".join(out)


def parse_json_object_text(text: str) -> dict[str, Any]:
    """Parse assistant text that should be a single JSON object.

    Tolerates markdown code fences, leading / trailing prose around the
    first ``{...}`` block, and raw control characters inside strings.
    """
    cleaned = strip_code_fences(text)
    candidates = [cleaned]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        candidates.append(cleaned[start : end + 1])
    last_error: json.JSONDecodeError | None = None
    for candidate in candidates:
        for blob in (candidate, escape_raw_controls_in_json_strings(candidate)):
            try:
                parsed = json.loads(blob)
            except json.JSONDecodeError as exc:
                last_error = exc
                continue
            if isinstance(parsed, str):
                try:
                    parsed = json.loads(parsed)
                except json.JSONDecodeError as exc:
                    last_error = exc
                    continue
            if isinstance(parsed, dict):
                return parsed
            raise OpenRouterError("Model response payload is not an object")
    if start < 0 or end <= start:
        raise OpenRouterError("Model response is not a JSON object") from None
    raise OpenRouterError("Model response is not valid JSON") from last_error
