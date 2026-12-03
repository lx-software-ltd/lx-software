"""Turn an OpenRouter 200 body into a completion or an OpenRouterError.

OpenRouter sends HTTP 200 as soon as a provider accepts the request. A
failure after that point is an ``error`` object in the body, often with
no ``choices``, or a choice whose ``finish_reason`` is ``error``.
``chat_completion`` raises that inside its model loop so the status still
selects the provider-ignore retry, the fallback walk, and the staff
credit park. Partial text beside that failure is not a finished answer.
"""

from __future__ import annotations

import json
from typing import Any

from openrouter_message import OpenRouterError

_MISSING_CHOICES = "OpenRouter response choices are missing"
_INVALID_CHOICE = "OpenRouter response choice has invalid shape"
_FINISH_ERROR = "OpenRouter response finished with error"
_BODY_LIMIT = 4000


def require_completion(payload: dict[str, Any]) -> dict[str, Any]:
    """Return ``payload`` when it has a choice that is not a provider failure.

    An ``error`` object keeps its code as ``status`` and its JSON as
    ``body``, including when the choice also holds text. ``finish_reason``
    ``error`` with no envelope is status 502. Missing, null, or empty
    ``choices``, and a first choice that is not an object, are status 502.
    """
    err = _error_dict(payload.get("error"))
    if err is None:
        err = _choice_error(payload)
    if err is not None:
        raise _from_envelope(payload, err)
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise OpenRouterError(_with_id(payload, _MISSING_CHOICES), status=502, body=_body(payload))
    first = choices[0]
    if not isinstance(first, dict):
        raise OpenRouterError(_with_id(payload, _INVALID_CHOICE), status=502, body=_body(payload))
    if str(first.get("finish_reason") or "") == "error":
        raise OpenRouterError(_with_id(payload, _FINISH_ERROR), status=502, body=_body(payload))
    return payload


def _choice_error(payload: dict[str, Any]) -> dict[str, Any] | None:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return None
    return _error_dict(choices[0].get("error"))


def _error_dict(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    if str(value.get("message") or "").strip() or _status(value.get("code")) is not None:
        return value
    return None


def _status(code: Any) -> int | None:
    # ``bool`` is an ``int``; a JSON boolean is not an HTTP status.
    if isinstance(code, bool):
        return None
    if isinstance(code, int):
        return code
    if isinstance(code, str) and code.strip().isdigit():
        return int(code.strip())
    return None


def _generation_id(payload: dict[str, Any]) -> str:
    return str(payload.get("id") or "").strip()[:80]


def _with_id(payload: dict[str, Any], message: str) -> str:
    gen_id = _generation_id(payload)
    if gen_id:
        return f"{message} ({gen_id})"
    return message


def _from_envelope(payload: dict[str, Any], err: dict[str, Any]) -> OpenRouterError:
    status = _status(err.get("code"))
    message = str(err.get("message") or "OpenRouter provider error").replace("\n", " ").strip()
    if len(message) > 180:
        message = f"{message[:180]}..."
    raw_meta = err.get("metadata")
    meta = raw_meta if isinstance(raw_meta, dict) else {}
    error_type = str(meta.get("error_type") or "").strip()
    detail = f"{error_type}: {message}" if error_type else message
    detail = _with_id(payload, detail)
    if status is None:
        text = f"OpenRouter request failed: {detail}"
    else:
        text = f"OpenRouter request failed with status {status}: {detail}"
    return OpenRouterError(text, status=status, body=_body(payload))


def _body(payload: dict[str, Any]) -> str:
    text = json.dumps(payload)
    if len(text) <= _BODY_LIMIT:
        return text
    choices = payload.get("choices")
    choice_err = None
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        choice_err = choices[0].get("error")
    compact = {
        "id": payload.get("id"),
        "error": payload.get("error") if isinstance(payload.get("error"), dict) else choice_err,
    }
    return json.dumps(compact)
