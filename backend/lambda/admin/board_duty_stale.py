"""Close duty and target tasks that have been waiting on the founder for three days."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import board_hk
import board_store

STALE_HOURS = 72
_KEEP_PHASES = frozenset({"collision", "rejected", "partial", "failed", "invalid"})
_ORIGINS = frozenset({"duty", "target"})


def close_stale(table: Any) -> int:
    """Cancel parked duty tasks older than three days. Return how many closed."""
    cutoff = board_hk.to_iso(board_hk.now_hkt() - timedelta(hours=STALE_HOURS))
    closed = 0
    for status in ("needs_owner", "failed"):
        for task in board_store.list_tasks(table, status, limit=200):
            if str(task.get("origin") or "") not in _ORIGINS:
                continue
            if str(task.get("importPhase") or "") in _KEEP_PHASES:
                continue
            if str(task.get("createdAt") or "") >= cutoff:
                continue
            task_id = str(task.get("taskId") or "")
            if not task_id:
                continue
            import board_staff

            try:
                board_staff.cancel_task(
                    table,
                    task_id,
                    "board_staff:stale",
                    reason="Closed after three days waiting. It is listed on the daily review.",
                    record_failure=False,
                )
            except board_staff.StaffError:
                continue
            closed += 1
    if closed:
        day = board_hk.today_hkt()
        prior = board_store.get_cache(table, f"review:stale-closed:{day}")
        already = 0
        if prior and isinstance(prior.get("payload"), dict):
            try:
                already = int(prior["payload"].get("count") or 0)
            except (TypeError, ValueError):
                already = 0
        board_store.put_cache(
            table,
            f"review:stale-closed:{day}",
            {"count": already + closed},
            ttl_seconds=3 * 86400,
        )
    return closed


def closed_today(table: Any, date_hkt: str | None = None) -> int:
    day = date_hkt or board_hk.today_hkt()
    hit = board_store.get_cache(table, f"review:stale-closed:{day}")
    if not hit or not isinstance(hit.get("payload"), dict):
        return 0
    try:
        return int(hit["payload"].get("count") or 0)
    except (TypeError, ValueError):
        return 0
