"""Read a chair phase reply that may be a JSON array.

``parse_json_object_text`` stays an object parser for every other caller.
An agenda or a challenge may answer with a top-level array of objects.
Minutes are one object, so an array is asked once and then the meeting
fails. The retry includes the reply that could not be read.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from openrouter_client import OpenRouterError, add_usage, parse_json_object_text
from openrouter_message import strip_code_fences

_SHAPES = {
    "items": '{"items":[{"title":"","question":"","whyNow":""}]}',
    "conflicts": '{"conflicts":[{"topic":"","summary":"","askedOf":[],"question":""}]}',
}
_MINUTES_SHAPE = "one JSON object with the minutes keys you were asked for"


def chair_object(
    call: Callable[..., Any],
    doc: dict[str, Any],
    messages: list[dict[str, Any]],
    *,
    list_key: str | None,
    tag: str,
    tokens: int,
    phase: str = "",
) -> tuple[dict[str, Any], Any]:
    """One chair JSON call. An array is accepted when ``list_key`` is set."""
    import board_budget

    mode = str(doc.get("mode") or "")
    budget = board_budget.phase_budget(mode, phase, tokens) if phase else {"max_tokens": tokens}
    return read_phase(call, messages, list_key=list_key, json_mode=True, temperature=0.3, tag=tag, **budget)


def read_phase(
    call: Callable[..., Any],
    messages: list[dict[str, Any]],
    *,
    list_key: str | None,
    **kwargs: Any,
) -> tuple[dict[str, Any], Any]:
    """Return ``(object, completion)``. Asks once when the reply is not an object."""
    completion = call(messages=messages, **kwargs)
    data = as_object(completion.text, list_key=list_key)
    if data is not None:
        return data, completion
    follow = [
        *messages,
        {"role": "assistant", "content": str(completion.text or "")},
        {"role": "user", "content": retry_prompt(completion.text, list_key=list_key)},
    ]
    retry = dict(kwargs)
    retry["tag"] = str(kwargs.get("tag") or "board_meeting") + "_retry"
    second = call(messages=follow, **retry)
    data = as_object(second.text, list_key=list_key)
    second.usage = add_usage(completion.usage, second.usage)
    if data is None:
        raise OpenRouterError("Model response payload is not an object")
    return data, second


def as_object(text: str, *, list_key: str | None) -> dict[str, Any] | None:
    parsed = _load(text)
    if isinstance(parsed, dict):
        return parsed
    if list_key and isinstance(parsed, list) and all(isinstance(item, dict) for item in parsed):
        return {list_key: parsed}
    return None


def retry_prompt(text: str, *, list_key: str | None) -> str:
    detail = "Model response payload is not an object" if _load(text) is not None else "invalid JSON"
    shape = _SHAPES.get(list_key or "", _MINUTES_SHAPE)
    return (
        "Your previous reply could not be read (" + detail + "). "
        "Return one JSON object only: " + shape + ". No markdown and no prose outside the JSON."
    )


def _load(text: str) -> Any:
    cleaned = strip_code_fences(text or "").strip()
    start_obj = cleaned.find("{")
    start_arr = cleaned.find("[")
    if start_arr >= 0 and (start_obj < 0 or start_arr < start_obj):
        end = cleaned.rfind("]")
        if end > start_arr:
            try:
                parsed = json.loads(cleaned[start_arr : end + 1])
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, list):
                return parsed
    try:
        return parse_json_object_text(text)
    except OpenRouterError:
        return None
