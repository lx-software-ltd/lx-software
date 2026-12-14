"""Read a chair phase reply that may be a JSON array.

``parse_json_object_text`` stays an object parser for every other caller.
An agenda or a challenge may answer with a top-level array, or with one
list under another name. A blank or empty agenda is asked once. Minutes
are one object. The retry shares the phase timeout and, if it still
fails, the meeting error keeps a short extract of the reply.
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable, TypeGuard

from contract_constants import BOARD_PHASE_OPENROUTER_TIMEOUT_SECONDS
from openrouter_client import OpenRouterError, add_usage, parse_json_object_text
from openrouter_message import strip_code_fences

_CONTENT = {
    "items": ("title", "question"),
    "conflicts": ("topic", "summary"),
}
_SHAPES = {
    "items": (
        '{"items":[{"title":"short decision title, at most 90 characters",'
        '"question":"the exact question the board must answer",'
        '"whyNow":"one sentence on why this is today\'s decision"}]}'
    ),
    "conflicts": (
        '{"conflicts":[{"topic":"short name of the disagreement, at most 90 characters",'
        '"summary":"what the two sides disagree about, at most 80 words",'
        '"askedOf":["persona ids who must answer"],'
        '"question":"the pointed question you want answered"}]}'
    ),
}
_MINUTES_SHAPE = "one JSON object with the minutes keys you were asked for"
_REPLY_EXTRACT = 180
_MISSING = object()
_SCALAR = object()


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
    if not phase and tag == "board_meeting_agenda":
        phase = "agenda"
    budget = (
        board_budget.phase_budget(mode, phase, tokens, str(doc.get("purpose") or ""))
        if phase
        else {"max_tokens": tokens}
    )
    return read_phase(
        call,
        messages,
        list_key=list_key,
        json_mode=True,
        temperature=0.3,
        tag=tag,
        phase_seconds=float(BOARD_PHASE_OPENROUTER_TIMEOUT_SECONDS),
        **budget,
    )


def read_phase(
    call: Callable[..., Any],
    messages: list[dict[str, Any]],
    *,
    list_key: str | None,
    **kwargs: Any,
) -> tuple[dict[str, Any], Any]:
    """Return ``(object, completion)``. Asks once when the reply cannot be used.

    The second call gets only the time still left in ``phase_seconds``.
    """
    phase_seconds = float(kwargs.pop("phase_seconds", BOARD_PHASE_OPENROUTER_TIMEOUT_SECONDS))
    started = time.monotonic()
    completion = call(messages=messages, **kwargs)
    data = as_object(completion.text, list_key=list_key)
    if data is not None:
        return data, completion
    cut = _cut_off(completion)
    left = phase_seconds - (time.monotonic() - started)
    if left < 1.0:
        raise OpenRouterError(
            failure_message(completion.text, list_key=list_key, late=True, cut=cut),
            usage=getattr(completion, "usage", None),
        )
    follow = [
        *messages,
        {"role": "assistant", "content": str(completion.text or "")},
        {"role": "user", "content": retry_prompt(completion.text, list_key=list_key, cut=cut)},
    ]
    retry = dict(kwargs)
    retry["tag"] = str(kwargs.get("tag") or "board_meeting") + "_retry"
    retry["timeout"] = left
    if cut:
        import board_budget

        retry["max_tokens"] = max(int(kwargs.get("max_tokens") or 0), board_budget.CUT_OFF_RETRY_TOKENS)
    second = call(messages=follow, **retry)
    data = as_object(second.text, list_key=list_key)
    second.usage = add_usage(completion.usage, second.usage)
    if data is None:
        raise OpenRouterError(
            failure_message(second.text, list_key=list_key, cut=_cut_off(second)),
            usage=getattr(second, "usage", None),
        )
    return data, second


def as_object(text: str, *, list_key: str | None) -> dict[str, Any] | None:
    """An object this phase can use, or None when the reply should be asked again."""
    if _tool_shaped(text):
        return None
    parsed = _load(text)
    if list_key is None:
        if isinstance(parsed, list) and len(parsed) == 1 and isinstance(parsed[0], dict):
            return parsed[0]
        return parsed if isinstance(parsed, dict) else None
    rows = _rows(parsed, list_key)
    if rows is None:
        return None
    return {list_key: rows}


def retry_prompt(text: str, *, list_key: str | None, cut: bool = False) -> str:
    if _tool_shaped(text):
        return (
            "Your previous reply was a tool call. This meeting has no tools. Return the JSON object and nothing else."
        )
    shape = _SHAPES.get(list_key or "", _MINUTES_SHAPE)
    problem = "it was cut off at the token limit before the JSON closed" if cut else _problem(text, list_key=list_key)
    shorter = "Write compact JSON with no indentation, and keep every summary short. " if cut else ""
    return (
        "Your previous reply could not be used (" + problem + "). "
        "Return one JSON object only, and put the board's real answer in every field: "
        + shape
        + ". "
        + shorter
        + "Do not copy the field descriptions. No markdown and no prose outside the JSON."
    )


def failure_message(text: str, *, list_key: str | None, late: bool = False, cut: bool = False) -> str:
    """What the meeting row stores when the reply still cannot be used."""
    problem = _problem(text, list_key=list_key)
    if cut:
        lead = "Model response was cut off at the token limit"
    elif problem == "it was not an object":
        lead = "Model response payload is not an object"
    elif problem == "it was not valid JSON":
        lead = "Model response is not valid JSON"
    elif problem == "it was empty":
        lead = "Model response is empty"
    else:
        lead = "Model response could not be used (" + problem + ")"
    snippet = " ".join(str(text or "").split())[:_REPLY_EXTRACT]
    message = lead if not snippet else lead + ". Reply: " + snippet
    if late:
        message += " No time left to ask again."
    return message[:500]


def _cut_off(completion: Any) -> bool:
    return str(getattr(completion, "finish_reason", "") or "") == "length"


def _rows(parsed: Any, list_key: str) -> list[Any] | None:
    if isinstance(parsed, list):
        if _usable(parsed, list_key):
            return parsed
        if list_key == "conflicts" and not parsed:
            return []
        return None
    if not isinstance(parsed, dict):
        return None
    direct = parsed.get(list_key)
    if _usable(direct, list_key):
        return list(direct)
    others = [value for value in parsed.values() if _usable(value, list_key) and value is not direct]
    if len(others) == 1:
        return list(others[0])
    if list_key == "conflicts" and isinstance(direct, list) and not direct and not others:
        return []
    return None


def _usable(value: Any, list_key: str) -> TypeGuard[list[dict[str, Any]]]:
    if not isinstance(value, list) or not value or not all(isinstance(item, dict) for item in value):
        return False
    keys = _CONTENT[list_key]
    return any(str(item.get(key) or "").strip() for item in value for key in keys)


def _tool_shaped(text: str) -> bool:
    blob = str(text or "")
    lower = blob.lower()
    if "tool_call" in lower or "<tool" in lower:
        return True
    return _has_call(_load(blob))


def _has_call(value: Any) -> bool:
    if isinstance(value, dict):
        if "name" in value and "arguments" in value:
            return True
        calls = value.get("tool_calls")
        return isinstance(calls, list) and any(_has_call(item) for item in calls)
    if isinstance(value, list):
        return any(_has_call(item) for item in value)
    return False


def _problem(text: str, *, list_key: str | None) -> str:
    if not str(text or "").strip():
        return "it was empty"
    parsed = _load(text)
    if parsed is None:
        return "it was not valid JSON"
    if parsed is _SCALAR or list_key is None or not isinstance(parsed, (dict, list)):
        return "it was not an object"
    if isinstance(parsed, dict):
        usable = [key for key, value in parsed.items() if _usable(value, list_key)]
        if len(usable) > 1:
            noun = "agenda" if list_key == "items" else "conflict"
            return "it named more than one " + noun + " list"
    if isinstance(parsed, list) and not all(isinstance(item, dict) for item in parsed):
        return "it was not a list of objects"
    if list_key == "items":
        return "the agenda was empty" if _empty_list(parsed, "items") else "the agenda fields were blank"
    return (
        "the conflict list was empty" if _empty_list(parsed, "conflicts") else "the conflicts had no topic or summary"
    )


def _empty_list(parsed: Any, list_key: str) -> bool:
    if isinstance(parsed, list):
        return not parsed
    if isinstance(parsed, dict):
        value = parsed.get(list_key)
        return isinstance(value, list) and not value
    return False


def _load(text: str) -> Any:
    cleaned = strip_code_fences(text or "").strip()
    try:
        whole = json.loads(cleaned)
    except json.JSONDecodeError:
        whole = _MISSING
    if whole is not _MISSING:
        return whole if isinstance(whole, (dict, list)) else _SCALAR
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
