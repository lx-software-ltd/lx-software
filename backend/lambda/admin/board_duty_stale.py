"""Close duty and target tasks that have been waiting on the founder for three days."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import board_hk
import board_store

STALE_HOURS = 72
_KEEP_PHASES = frozenset({"collision", "rejected", "partial", "failed", "invalid"})
_ORIGINS = frozenset({"duty", "target"})
_SCAN = 1000


def close_stale(table: Any) -> int:
    """Cancel parked duty tasks older than three days. Return how many closed.

    Age is measured from when the task was last parked (``updatedAt``), not
    from when it was created.
    """
    cutoff = board_hk.to_iso(board_hk.now_hkt() - timedelta(hours=STALE_HOURS))
    closed = 0
    briefs: list[str] = []
    for status in ("needs_owner", "failed"):
        for task in board_store.list_tasks(table, status, limit=_SCAN):
            if str(task.get("origin") or "") not in _ORIGINS:
                continue
            if str(task.get("importPhase") or "") in _KEEP_PHASES:
                continue
            parked = str(task.get("updatedAt") or task.get("createdAt") or "")
            if not parked or parked >= cutoff:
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
            label = " ".join(str(task.get("brief") or task_id).split())[:120]
            briefs.append(label or task_id)
            closed += 1
    if closed:
        day = board_hk.today_hkt()
        already, prior_briefs = closed_report(table, day)
        board_store.put_cache(
            table,
            f"review:stale-closed:{day}",
            {"count": already + closed, "briefs": (prior_briefs + briefs)[:20]},
            ttl_seconds=3 * 86400,
        )
    return closed


def closed_report(table: Any, date_hkt: str | None = None) -> tuple[int, list[str]]:
    """How many duty tasks were closed today, and a short brief for each."""
    day = date_hkt or board_hk.today_hkt()
    hit = board_store.get_cache(table, f"review:stale-closed:{day}")
    if not hit or not isinstance(hit.get("payload"), dict):
        return 0, []
    payload = hit["payload"]
    try:
        count = int(payload.get("count") or 0)
    except (TypeError, ValueError):
        count = 0
    briefs = [str(item) for item in (payload.get("briefs") or []) if str(item or "").strip()]
    return count, briefs[:20]


def closed_today(table: Any, date_hkt: str | None = None) -> int:
    return closed_report(table, date_hkt)[0]
