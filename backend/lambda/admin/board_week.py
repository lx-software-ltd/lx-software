"""Which calendar items fit the founder's week.

Items more than seven days overdue leave the minute cap. Items with no
estimate are named, not treated as fifteen minutes. Rank is the priority,
then the due date. Anything due after this week stays off every list.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import board_hk


def _minutes(item: dict[str, Any]) -> int:
    raw = item.get("minutes")
    try:
        value = int(str(raw)) if raw not in (None, "") else 0
    except (TypeError, ValueError):
        value = 0
    return value if value > 0 else 0


def _priority(item: dict[str, Any]) -> int:
    raw = item.get("priority")
    if raw in (1, "1", "pinned") or item.get("pinned"):
        return 1
    blob = " ".join(str(item.get(key) or "") for key in ("category", "kind", "channel", "title")).lower()
    if raw in (2, "2") or item.get("channel") or item.get("partner"):
        return 2
    if "outreach" in blob or item.get("category") in ("publish", "pitch"):
        return 2
    return 3


def _due_day(item: dict[str, Any]) -> str:
    return str(item.get("due") or item.get("dueDate") or "")[:10]


def _overdue_days(item: dict[str, Any], today: str) -> int:
    day = _due_day(item)
    if len(day) < 10:
        return 0
    try:
        return (date.fromisoformat(today) - date.fromisoformat(day)).days
    except ValueError:
        return 0


def _in_this_week(item: dict[str, Any], today: str) -> bool:
    day = _due_day(item)
    if len(day) < 10:
        return True
    try:
        end = (date.fromisoformat(today) + timedelta(days=6)).isoformat()
    except ValueError:
        return True
    return day <= end


def fit(items: list[dict[str, Any]], cap: int | None, *, today: str | None = None) -> dict[str, Any]:
    """Keep this week's estimated items that fit. Overdue by more than 7 days is a third list."""
    day = today or board_hk.today_hkt()
    overdue: list[dict[str, Any]] = []
    needs: list[dict[str, Any]] = []
    ranked: list[dict[str, Any]] = []
    for item in items:
        if not _in_this_week(item, day):
            continue
        if _overdue_days(item, day) > 7:
            overdue.append(item)
            continue
        if _minutes(item) <= 0:
            needs.append(item)
            continue
        copied = dict(item)
        copied["minutes"] = _minutes(item)
        ranked.append(copied)
    ranked.sort(key=lambda item: (_priority(item), _due_day(item) or "9999", str(item.get("title") or "")))
    if cap is None:
        used = sum(int(item.get("minutes") or 0) for item in ranked)
        return {"cap": None, "kept": ranked, "cut": [], "overdue": overdue, "needsEstimate": needs, "used": used}
    kept: list[dict[str, Any]] = []
    cut: list[dict[str, Any]] = []
    used = 0
    for item in ranked:
        minutes = int(item.get("minutes") or 0)
        if used + minutes <= cap:
            kept.append(item)
            used += minutes
        else:
            cut.append(item)
    return {"cap": cap, "kept": kept, "cut": cut, "overdue": overdue, "needsEstimate": needs, "used": used}
