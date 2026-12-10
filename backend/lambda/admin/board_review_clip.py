"""Digest text: keep a sentence, keep plain text, drop a raw JSON dump."""

from __future__ import annotations

import json
from typing import Any

_ABBREVIATIONS = ("e.g.", "i.e.", "etc.", "vs.", "mr.", "mrs.", "dr.", "inc.", "ltd.")
_PROSE_KEYS = ("summary", "text", "body", "message", "preview")


def clip(text: Any, limit: int) -> str:
    raw = " ".join(str(text or "").split())
    if len(raw) <= limit:
        return raw
    window = raw[: limit - 1]
    stop = _boundary(window)
    if stop < limit // 3:
        return window.rstrip() + "…"
    return window[: stop + 1].rstrip()


def preview(value: Any, *, limit: int) -> str:
    """Clip plain text or a prose field. A raw JSON object or array is dropped."""
    if isinstance(value, str):
        parsed = _json_container(value)
        if parsed is None:
            return clip(value, limit)
        value = parsed
    if not isinstance(value, dict):
        return ""
    picked = next((value.get(key) for key in _PROSE_KEYS if isinstance(value.get(key), str) and value.get(key)), "")
    return clip(picked, limit) if picked else ""


def _json_container(value: str) -> dict[str, Any] | list[Any] | None:
    text = value.strip()
    if not text or text[0] not in "{[":
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, (dict, list)):
        return parsed
    return None


def _boundary(window: str) -> int:
    for index in range(len(window) - 1, -1, -1):
        char = window[index]
        if char not in ".!?":
            continue
        nxt = window[index + 1] if index + 1 < len(window) else ""
        if nxt not in ("", " "):
            continue
        if char == "." and _not_a_sentence(window, index):
            continue
        return index
    return -1


def _not_a_sentence(window: str, index: int) -> bool:
    if index > 0 and window[index - 1].isdigit():
        return True
    start = window.rfind(" ", 0, index) + 1
    token = window[start : index + 1].lower()
    if token in _ABBREVIATIONS:
        return True
    return "://" in token or token.startswith("www.")
