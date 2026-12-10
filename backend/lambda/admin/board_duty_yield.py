"""How each duty ended, and which duties are paused.

Prospect qualification (``target-qualify``) is paused until its brief carries
the inputs it currently spends a full run finding. Other duties stay on.
"""

from __future__ import annotations

from typing import Any

import board_phase2
import board_store

_CACHE = "duty-yield"


def is_paused(settings: dict[str, Any], duty_id: str) -> bool:
    return board_phase2.duty_paused(settings, duty_id)


def duty_base(task: dict[str, Any]) -> str:
    """Duty id from ``seat:duty:slot`` or from ``duty:slot`` (prospect qualification)."""
    ref = task.get("eventRef") or {}
    if not isinstance(ref, dict) or str(ref.get("kind") or "") != "duty":
        return ""
    parts = [part for part in str(ref.get("id") or "").split(":") if part]
    if len(parts) >= 3:
        return parts[1]
    return parts[0] if parts else ""


def recount(table: Any) -> dict[str, dict[str, int]]:
    """Count how runs ended. Waiting for a first review is not a return."""
    totals: dict[str, dict[str, int]] = {}

    def bump(duty: str, key: str) -> None:
        row = totals.setdefault(duty, {"delivered": 0, "returned": 0, "blocked": 0})
        row[key] += 1

    for status in ("delivered", "needs_owner", "queued", "running", "review"):
        for task in board_store.list_tasks(table, status, limit=200):
            duty = duty_base(task)
            if not duty:
                continue
            try:
                revisions = int(task.get("revisions") or 0)
            except (TypeError, ValueError):
                revisions = 0
            if status == "delivered":
                bump(duty, "delivered")
            elif status == "needs_owner":
                bump(duty, "blocked")
            elif revisions > 0:
                bump(duty, "returned")
    board_store.put_cache(table, _CACHE, {"duties": totals}, ttl_seconds=14 * 86400)
    return totals


def read(table: Any) -> dict[str, dict[str, int]]:
    hit = board_store.get_cache(table, _CACHE)
    payload = hit.get("payload") if isinstance(hit, dict) else None
    duties = payload.get("duties") if isinstance(payload, dict) else None
    return duties if isinstance(duties, dict) else {}
