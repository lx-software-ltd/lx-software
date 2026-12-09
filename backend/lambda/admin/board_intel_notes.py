"""Change-note helpers for market intelligence briefs."""

from __future__ import annotations

import re
from typing import Any

import board_store

_EMPTY_CHANGE = re.compile(
    r"\bno(?:\s+\w+){0,4}\s+changes?\b|\bnothing\s+changed\b|\bno\s+meaningful\s+change",
    re.I,
)


def summary_reports_no_change(summary: str) -> bool:
    """True when the desk summary says the page did not meaningfully change."""
    return bool(_EMPTY_CHANGE.search(" ".join(str(summary or "").split())))


def watch_names(table: Any) -> dict[str, str]:
    """``watchId`` → name from raw watch rows (no ``public_watch`` pass)."""
    return {
        str(watch.get("watchId") or ""): str(watch.get("name") or "").strip()
        for watch in board_store.list_watches(table)
        if watch.get("watchId") and str(watch.get("name") or "").strip()
    }


def change_brief_line(change: dict[str, Any], *, names: dict[str, str] | None = None) -> str:
    """One market-brief bullet: competitor name, desk summary, and URL.

    The live watchlist name wins when ``watchId`` still resolves; stored
    ``watchName`` is only for a watch that has been removed.
    """
    watch_id = str(change.get("watchId") or "")
    name = str((names or {}).get(watch_id) or change.get("watchName") or "").strip()
    summary = str(change.get("summary") or "Page content changed.").strip() or "Page content changed."
    url = str(change.get("url") or "").strip()
    body = f"{name}: {summary}" if name else summary
    return f"- {body} ({url})" if url else f"- {body}"
