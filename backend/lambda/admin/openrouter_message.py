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

    def __init__(
        self, message: str, *, status: int | None = None, body: str = "", usage: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.body = body
        self.usage = usage


def assistant_fields(payload: dict[str, Any]) -> tuple[str, str]:
    """Return ``(content, reasoning)`` without substituting one for the other."""
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return "", ""
    message = choices[0].get("message")
    if not isinstance(message, dict):
        return "", ""
    content = _content_to_text(message.get("content")).strip()
    reasoning = ""
    for key in ("reasoning", "reasoning_content"):
        extra = _content_to_text(message.get(key)).strip()
        if extra:
            reasoning = extra
            break
    return content, reasoning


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
# Longer words come first so ``okay`` wins over ``ok``.
_STATUS_WORDS = ("okay", "writing", "proceed", "final", "done", "go", "ok")
_STATUS_WORD = "(?:" + "|".join(_STATUS_WORDS) + ")"
_STATUS_SENTENCE_RE = re.compile(rf"(?i){_STATUS_WORD}(?:\s*,\s*{_STATUS_WORD})*[.!?]?")
_STATUS_TOKEN = re.compile(rf"(?i)\b{_STATUS_WORD}(?:[.!?]|(?![A-Za-z]))")
_STATUS_GLUED = re.compile(rf"(?i)({_STATUS_WORD})([.!?])([A-Za-z]+)\Z")
_STATUS_SPLIT = re.compile(r"(\n+|(?<=[.!?])\s+)")
_STATUS_RUN = 3
_STATUS_REPLY_WORDS = 2


def _clean_token(part: str) -> str:
    token = part.strip()
    token = re.sub(r"^[-*]+\s+", "", token)
    return token.strip("*_`\"'")


def _is_fragment(token: str) -> bool:
    """True when ``token`` is a status word cut off before its last letter."""
    if not token.isalpha() or token.lower() in _STATUS_WORDS:
        return False
    low = token.lower()
    return any(word.startswith(low) and low != word for word in _STATUS_WORDS)


def _separate_jammed(text: str) -> str:
    """Put a line break between ``Go.Final`` so each word is its own sentence."""
    matches = list(_STATUS_TOKEN.finditer(text))
    inserts = [
        matches[i + 1].start() for i in range(len(matches) - 1) if text[matches[i].end() : matches[i + 1].start()] == ""
    ]
    if not inserts:
        return text
    chunks: list[str] = []
    cursor = 0
    for pos in inserts:
        chunks.append(text[cursor:pos])
        chunks.append("\n")
        cursor = pos
    chunks.append(text[cursor:])
    return "".join(chunks)


def _peel_fragment(text: str) -> str:
    """Split ``Writing.Wri`` so the cut-off tail is its own sentence."""
    match = _STATUS_GLUED.search(text)
    if match and _is_fragment(match.group(3)):
        return text[: match.start(3)] + "\n" + match.group(3)
    return text


def _status_sentence(part: str) -> bool:
    token = _clean_token(part)
    return bool(token) and bool(_STATUS_SENTENCE_RE.fullmatch(token))


def _status_word_count(part: str) -> int:
    token = _clean_token(part).rstrip(".!?").strip()
    if not token:
        return 0
    return len([word for word in re.split(r"\s*,\s*", token) if word])


def _entirely_status(parts: list[str]) -> bool:
    """True when the reply is only status words, at least two of them."""
    words = 0
    for index in range(0, len(parts), 2):
        piece = parts[index]
        if not piece.strip():
            continue
        if _status_sentence(piece):
            words += _status_word_count(piece)
            continue
        if _is_fragment(_clean_token(piece)):
            words += 1
            continue
        return False
    return words >= _STATUS_REPLY_WORDS


def _join_kept(parts: list[str], drop: set[int]) -> str:
    """Drop status sentences and keep the separators that were already there."""
    kept: list[str] = []
    started = False
    for index in range(0, len(parts), 2):
        if index in drop:
            continue
        if started:
            kept.append(parts[index - 1])
        kept.append(parts[index])
        started = True
    return "".join(kept)


def drop_status_sentences(text: str, *, min_run: int) -> str:
    """Remove status-only sentences.

    ``min_run`` 1 drops every such sentence (tool-turn replay). A higher
    ``min_run`` drops a repeated cycle. A reply that is only those words
    (two or more), including a cut-off tail, is removed either way. The
    original text is returned when nothing is removed.
    """
    original = text
    parts = _STATUS_SPLIT.split(_peel_fragment(_separate_jammed(text)))
    run: list[int] = []
    drop: set[int] = set()
    last = max(range(0, len(parts), 2), default=-1)

    def flush(extra: int | None = None) -> None:
        nonlocal run
        items = run if extra is None else [*run, extra]
        if len(items) >= min_run:
            drop.update(items)
        run = []

    for index in range(0, len(parts), 2):
        if _status_sentence(parts[index]):
            run.append(index)
            continue
        if index == last and run and _is_fragment(_clean_token(parts[index])):
            flush(index)
            continue
        flush()
    flush()
    if _entirely_status(parts):
        drop.update(index for index in range(0, len(parts), 2) if parts[index].strip())
    if not drop:
        return original
    return _join_kept(parts, drop)


def visible_chat_text(text: str) -> str:
    """Reply text with a status cycle removed.

    A reply that is not that cycle is returned unchanged, including one
    ``OK.`` inside a normal sentence. Tables, lists, and line breaks stay.
    """
    raw = text or ""
    body = re.sub(r"</?think>", "", raw, flags=re.IGNORECASE)
    dropped = drop_status_sentences(body, min_run=_STATUS_RUN)
    if dropped == body:
        return raw.strip()
    return dropped.strip()


def is_status_chatter(text: str) -> bool:
    """True when the reply is only a status cycle, including a cut-off tail."""
    raw = (text or "").strip()
    return bool(raw) and visible_chat_text(raw) == ""


def replay_content(text: str | None, *, with_tools: bool) -> str | None:
    """Assistant ``content`` to send back with a follow-up request.

    Beside tool calls, a status-only sentence is omitted so the next call
    does not learn to answer with it. A real sentence is kept as written.
    """
    if not with_tools:
        return text or None
    raw = (text or "").strip()
    if not raw:
        return None
    kept = drop_status_sentences(raw, min_run=1).strip()
    return kept or None


def assistant_replay(text: str | None, tool_calls: list[Any]) -> dict[str, Any]:
    """Assistant turn for the next request, without status-only content."""
    msg: dict[str, Any] = {"role": "assistant", "content": replay_content(text, with_tools=bool(tool_calls))}
    if tool_calls:
        msg["tool_calls"] = [call.as_message_entry() for call in tool_calls]
    return msg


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
