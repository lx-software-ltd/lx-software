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
    ref = task.get("eventRef") or {}
    if not isinstance(ref, dict) or str(ref.get("kind") or "") != "duty":
        return ""
    return str(ref.get("id") or "").split(":", 1)[0]


def recount(table: Any) -> dict[str, dict[str, int]]:
    totals: dict[str, dict[str, int]] = {}

    def bump(duty: str, key: str) -> None:
        row = totals.setdefault(duty, {"delivered": 0, "returned": 0, "blocked": 0})
        row[key] += 1

    for status, key in (("delivered", "delivered"), ("needs_owner", "blocked"), ("review", "returned")):
        for task in board_store.list_tasks(table, status, limit=200):
            duty = duty_base(task)
            if duty:
                bump(duty, key)
    board_store.put_cache(table, _CACHE, {"duties": totals}, ttl_seconds=14 * 86400)
    return totals


def read(table: Any) -> dict[str, dict[str, int]]:
    hit = board_store.get_cache(table, _CACHE)
    payload = hit.get("payload") if isinstance(hit, dict) else None
    duties = payload.get("duties") if isinstance(payload, dict) else None
    return duties if isinstance(duties, dict) else {}
