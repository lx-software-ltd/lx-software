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


def recount(table: Any) -> dict[str, dict[str, Any]]:
    """Count how runs ended, including revisions on a delivered task, and what the duty spent."""
    totals: dict[str, dict[str, Any]] = {}

    def row_for(duty: str) -> dict[str, Any]:
        return totals.setdefault(duty, {"delivered": 0, "returned": 0, "blocked": 0, "spendUsd": 0.0})

    for status in ("delivered", "needs_owner", "queued", "running", "review"):
        for task in board_store.list_tasks(table, status, limit=200):
            duty = duty_base(task)
            if not duty:
                continue
            row = row_for(duty)
            try:
                revisions = int(task.get("revisions") or 0)
            except (TypeError, ValueError):
                revisions = 0
            try:
                spent = float((task.get("usage") or {}).get("cost") or 0)
            except (TypeError, ValueError):
                spent = 0.0
            row["spendUsd"] = round(float(row["spendUsd"]) + spent, 4)
            if revisions > 0:
                row["returned"] += revisions
            if status == "delivered":
                row["delivered"] += 1
            elif status == "needs_owner":
                row["blocked"] += 1
    board_store.put_cache(table, _CACHE, {"duties": totals}, ttl_seconds=14 * 86400)
    return totals


def read(table: Any) -> dict[str, dict[str, int]]:
    hit = board_store.get_cache(table, _CACHE)
    payload = hit.get("payload") if isinstance(hit, dict) else None
    duties = payload.get("duties") if isinstance(payload, dict) else None
    return duties if isinstance(duties, dict) else {}
