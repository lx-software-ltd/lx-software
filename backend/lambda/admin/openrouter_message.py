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


# Models often put one of these words in ``content`` next to a tool call.
# Replaying that ack teaches the next call to answer with the same cycle.
_STATUS_WORD = re.compile(r"(?i)(?:okay|writing|final|go|ok)[.!?]?")
_STATUS_TOKEN = re.compile(r"(?i)\b(?:okay|writing|final|go|ok)(?:[.!?]|(?![A-Za-z]))")
_STATUS_SPLIT = re.compile(r"(\n+|(?<=[.!?])\s+)")
_STATUS_RUN = 4


def _separate_jammed(text: str) -> str:
    """Put a line break between ``Go.Final`` so each word is its own sentence."""
    matches = list(_STATUS_TOKEN.finditer(text))
    inserts = [
        matches[i + 1].start() for i in range(len(matches) - 1) if text[matches[i].end() : matches[i + 1].start()] == ""
    ]
    if not inserts:
        return text
    parts: list[str] = []
    cursor = 0
    for pos in inserts:
        parts.append(text[cursor:pos])
        parts.append("\n")
        cursor = pos
    parts.append(text[cursor:])
    return "".join(parts)


def _status_sentence(part: str) -> bool:
    token = part.strip()
    token = re.sub(r"^[-*]+\s+", "", token)
    token = token.strip("*_`\"'")
    return bool(token) and bool(_STATUS_WORD.fullmatch(token))


def drop_status_sentences(text: str, *, min_run: int) -> str:
    """Remove status-only sentences.

    ``min_run`` 1 drops every such sentence (tool-turn replay). ``min_run`` 4
    drops only a repeated cycle (a visible reply). The original text is
    returned when nothing is removed.
    """
    original = text
    parts = _STATUS_SPLIT.split(_separate_jammed(text))
    run: list[int] = []
    drop: set[int] = set()

    def flush() -> None:
        nonlocal run
        if len(run) >= min_run:
            drop.update(run)
        run = []

    for index in range(0, len(parts), 2):
        if _status_sentence(parts[index]):
            run.append(index)
        else:
            flush()
    flush()
    if not drop:
        return original
    kept = [parts[index].strip() for index in range(0, len(parts), 2) if index not in drop and parts[index].strip()]
    return "\n\n".join(kept)


def visible_chat_text(text: str) -> str:
    """Reply text with a Go/Final/OK/Writing cycle removed.

    A reply that is not that cycle is returned unchanged, including one
    ``OK.`` inside a normal sentence.
    """
    raw = text or ""
    body = re.sub(r"</?think>", "", raw, flags=re.IGNORECASE)
    dropped = drop_status_sentences(body, min_run=_STATUS_RUN)
    if dropped == body:
        return raw.strip()
    return dropped.strip()


def is_status_chatter(text: str) -> bool:
    """True when the reply is only a repeated status cycle."""
    raw = (text or "").strip()
    return bool(raw) and visible_chat_text(raw) == ""


def replay_content(text: str | None, *, with_tools: bool) -> str | None:
    """Assistant ``content`` to send back with a follow-up request.

    Beside tool calls, a status-only sentence is omitted so the next call
    does not learn to answer with it. A real sentence is kept.
    """
    if not with_tools:
        return text or None
    raw = (text or "").strip()
    if not raw:
        return None
    kept = drop_status_sentences(raw, min_run=1).strip()
    return kept or None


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
