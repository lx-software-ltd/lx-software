"""Graph HTTP failures, with ``code`` and ``error_subcode`` kept off the truncated message."""

from __future__ import annotations

import json
from typing import Any


class MetaError(RuntimeError):
    """User-facing Meta / webhook failure.

    ``status`` is the Graph HTTP code. ``code`` and ``subcode`` are the Graph
    error fields, parsed from the full body before the message is cut to 300
    characters.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: int | None = None,
        subcode: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.subcode = subcode


def graph_http_error(status: int, detail: str) -> MetaError:
    """Build a ``MetaError`` from a Graph error body. The message keeps 300 characters."""
    code, subcode = _codes(detail)
    shown = (detail or "")[:300]
    return MetaError(
        f"Meta Graph {status}: {shown or 'error'}",
        status=status,
        code=code,
        subcode=subcode,
    )


def _codes(detail: str) -> tuple[int | None, int | None]:
    err = _error_object(detail)
    if not isinstance(err, dict):
        return None, None
    return _as_int(err.get("code")), _as_int(err.get("error_subcode"))


def _error_object(detail: str) -> Any:
    parsed = _json_object(detail)
    if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
        return parsed["error"]
    return None


def _json_object(detail: str) -> Any:
    try:
        return json.loads(detail)
    except json.JSONDecodeError:
        pass
    start = detail.find("{")
    if start < 0:
        return None
    try:
        return json.loads(detail[start:])
    except json.JSONDecodeError:
        return None


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
