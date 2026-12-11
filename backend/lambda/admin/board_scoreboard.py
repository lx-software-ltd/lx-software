"""Target, actual and pace for the numbers the board can already read.

Search clicks and indexed pages stay on the table as "needs D5". A metric
with no stored target says so. A missing reading is unread, not zero.
Sessions are sessions: this table does not rename them as visitors.
"""

from __future__ import annotations

from typing import Any

import board_hk

_METRICS = (
    ("sessions", "Web sessions, last 7 days", False),
    ("conversions", "Web conversions, last 7 days", False),
    ("listings", "Listings", False),
    ("completeness", "Listing completeness", False),
    ("qualified", "Partnerships qualified this week", True),
    ("published", "Posts published", False),
    ("reach", "Post reach", False),
    ("founderMinutes", "Founder minutes used this week", True),
    ("searchClicks", "Search clicks", False),
    ("indexedPages", "Pages indexed", False),
)
_NEEDS_TOOL = frozenset({"searchClicks", "indexedPages"})


def build(facts: dict[str, Any], *, goals: dict[str, Any], weekday: int) -> list[dict[str, Any]]:
    """One row per metric. ``weekday`` is Monday 0, so pace can use the week so far."""
    rows = []
    for metric_id, label, weekly in _METRICS:
        if metric_id in _NEEDS_TOOL:
            rows.append(
                {
                    "id": metric_id,
                    "label": label,
                    "actual": None,
                    "target": None,
                    "pace": "needs D5",
                    "note": "needs D5",
                }
            )
            continue
        actual = facts.get(metric_id)
        target = _target(goals.get(metric_id))
        rows.append(
            {
                "id": metric_id,
                "label": label,
                "actual": actual,
                "target": target,
                "pace": _pace(actual, target, weekly=weekly, weekday=weekday),
                "note": "",
            }
        )
    return rows


def render(rows: list[dict[str, Any]]) -> str:
    lines = []
    for row in rows:
        if row.get("note") == "needs D5":
            lines.append(f"{row['label']}: needs D5.")
            continue
        actual = "unread" if row.get("actual") is None else _shown(row["id"], row.get("actual"))
        target = "none" if row.get("target") is None else _shown(row["id"], row.get("target"))
        pace = str(row.get("pace") or "unread")
        extra = f" ({row['actual']} of {row['target']})" if _of(row) else ""
        lines.append(f"{row['label']}: {actual}. Target: {target}. Pace: {pace}{extra}.")
    return "\n".join(lines)


def for_pack(table: Any, settings: dict[str, Any]) -> str:
    """Read what is cached, store today's rows, and return the text."""
    goals = _goals(settings)
    rows = build(_facts(table, settings), goals=goals, weekday=board_hk.as_hkt(board_hk.now_hkt()).weekday())
    _remember(table, rows)
    return render(rows)


def _goals(settings: dict[str, Any]) -> dict[str, Any]:
    """Qualified partnerships and founder minutes already have a setting. The rest stay unset."""
    import board_phase2
    import board_targets

    goals: dict[str, Any] = {
        "qualified": board_targets.weekly_target(settings),
        "founderMinutes": board_phase2.minutes_cap(settings),
    }
    stored = settings.get("goals")
    if isinstance(stored, dict):
        for key, value in stored.items():
            number = _target(value)
            if number is not None:
                goals[str(key)] = number
    return goals


def _facts(table: Any, settings: dict[str, Any]) -> dict[str, Any]:
    facts: dict[str, Any] = {}
    web = _call(lambda: __import__("board_web").digest_for_context(table))
    if isinstance(web, dict) and web.get("sessions") is not None:
        facts["sessions"] = _whole(web.get("sessions"))
    conversions = _call(lambda: _conversions(table))
    if conversions is not None:
        facts["conversions"] = conversions
    progress = _call(lambda: __import__("board_progress").snapshot(table, settings))
    if isinstance(progress, dict):
        listings = progress.get("listings") if isinstance(progress.get("listings"), dict) else {}
        if not listings.get("error") and listings.get("activities") is not None:
            facts["listings"] = _whole(listings.get("activities"))
        score = listings.get("completenessAvg")
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            facts["completeness"] = score
        partnerships = progress.get("partnerships") if isinstance(progress.get("partnerships"), dict) else {}
        if partnerships.get("qualifiedThisWeek") is not None:
            facts["qualified"] = _whole(partnerships.get("qualifiedThisWeek"))
    published, reach = _call(lambda: _content(table)) or (None, None)
    if published is not None:
        facts["published"] = published
    if reach is not None:
        facts["reach"] = reach
    minutes = _call(lambda: _founder_minutes(table))
    if minutes is not None:
        facts["founderMinutes"] = minutes
    return facts


def _conversions(table: Any) -> int | None:
    import board_store
    import board_web

    hit = board_store.get_cache(table, board_web.CONVERSIONS_CACHE)
    payload = hit.get("payload") if isinstance(hit, dict) else None
    if not isinstance(payload, dict):
        return None
    total = 0.0
    seen = False
    for prop in payload.get("properties") or []:
        if not isinstance(prop, dict):
            continue
        totals = prop.get("totals") if isinstance(prop.get("totals"), dict) else {}
        raw = totals.get("keyEvents")
        if raw is None:
            raw = totals.get("eventCount")
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            total += float(raw)
            seen = True
    return int(total) if seen else None


def _content(table: Any) -> tuple[int | None, int | None]:
    import board_content

    rows = board_content.list_for_api(table, limit=400)
    published = 0
    reach = 0.0
    seen = False
    for row in rows:
        if str(row.get("status") or "") != "published":
            continue
        published += 1
        metrics = (
            ((row.get("performance") or {}).get("metrics") or {}) if isinstance(row.get("performance"), dict) else {}
        )
        raw = metrics.get("reach")
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            reach += float(raw)
            seen = True
    return published, (int(reach) if seen else None)


def _founder_minutes(table: Any) -> int | None:
    from datetime import date, timedelta

    import board_calendar

    today = date.fromisoformat(board_hk.today_hkt())
    week_start = (today - timedelta(days=today.weekday())).isoformat()
    used = 0
    for item in board_calendar.list_items(table):
        if str(item.get("status") or "") != "done":
            continue
        due = str(item.get("dueDate") or "")[:10]
        if week_start <= due <= today.isoformat():
            used += _whole(item.get("minutes")) or 0
    return used


def _remember(table: Any, rows: list[dict[str, Any]]) -> None:
    import board_store

    try:
        board_store.put_cache(table, f"scoreboard:{board_hk.today_hkt()}", {"rows": rows}, ttl_seconds=21 * 86400)
    except Exception:
        return


def _pace(actual: Any, target: int | None, *, weekly: bool, weekday: int) -> str:
    if actual is None:
        return "unread"
    if target is None:
        return "no target"
    if target <= 0:
        return "off"
    number = _whole(actual)
    if number is None:
        return "unread"
    if number >= target:
        return "met"
    if not weekly:
        return "behind"
    bar = max(1, round(target * (weekday + 1) / 7))
    return "on pace" if number >= bar else "behind"


def _of(row: dict[str, Any]) -> bool:
    return (
        row.get("actual") is not None
        and row.get("target") not in (None, 0)
        and row.get("pace")
        in (
            "behind",
            "on pace",
            "met",
        )
    )


def _shown(metric_id: str, value: Any) -> str:
    if metric_id == "completeness" and isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{round(float(value) * 100)}%"
    return str(value)


def _target(value: Any) -> int | None:
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _whole(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _call(fn: Any) -> Any:
    try:
        return fn()
    except Exception:
        return None
