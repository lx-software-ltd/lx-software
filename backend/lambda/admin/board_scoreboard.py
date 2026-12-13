"""Target, actual and pace for the numbers the board can already read.

Search clicks and sitemap URLs stay "needs D5" until Search Console has
answered for the configured site. Sitemap URLs are a stock: the weekday
pace bar does not apply. A metric with no stored target says so. A missing
reading is unread, not zero.
Sessions are sessions: this table does not rename them as visitors.

Founder minutes are a cap, not a quota. The first reading of a Hong Kong
day is the one kept. Listings come from the catalog cache, never a live
product-database query.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import board_hk

_METRICS = (
    ("sessions", "Web sessions, last 7 days", False),
    ("conversions", "Web conversions, last 7 days", False),
    ("listings", "Listings", False),
    ("completeness", "Listing completeness", False),
    ("qualified", "Partnerships qualified this week", True),
    ("published", "Posts published, last 7 days", False),
    ("reach", "Post reach, last 7 days", False),
    ("founderMinutes", "Founder minutes used this week", False),
    ("searchClicks", "Search clicks", False),
    ("sitemapUrls", "URLs in sitemap", False),
)
_NEEDS_TOOL = frozenset({"searchClicks", "sitemapUrls"})
_STOCKS = frozenset({"sitemapUrls"})
_CAPS = frozenset({"founderMinutes"})
_GOAL_IDS = (
    "sessions",
    "conversions",
    "listings",
    "completeness",
    "qualified",
    "published",
    "reach",
    "founderMinutes",
)


def build(facts: dict[str, Any], *, goals: dict[str, Any], weekday: int) -> list[dict[str, Any]]:
    """One row per metric. ``weekday`` is Monday 0, so pace can use the week so far."""
    rows: list[dict[str, Any]] = []
    for metric_id, label, weekly in _METRICS:
        if metric_id in _NEEDS_TOOL and metric_id not in facts:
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
        target = _goal_number(metric_id, goals.get(metric_id))
        if metric_id in _STOCKS:
            pace = _stock_pace(actual, target)
        elif metric_id in _CAPS:
            pace = _cap_pace(actual, target)
        else:
            pace = _pace(actual, target, weekly=weekly, weekday=weekday)
        rows.append(
            {
                "id": metric_id,
                "label": label,
                "actual": actual,
                "target": target,
                "pace": pace,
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
        if row["id"] in _CAPS:
            lines.append(_cap_line(row))
            continue
        actual = "unread" if row.get("actual") is None else _shown(row["id"], row.get("actual"))
        target = "none" if row.get("target") is None else _shown(row["id"], row.get("target"))
        pace = str(row.get("pace") or "unread")
        extra = f" ({_pair(row)})" if _of(row) else ""
        lines.append(f"{row['label']}: {actual}. Target: {target}. Pace: {pace}{extra}.")
    return "\n".join(lines)


def for_pack(table: Any, settings: dict[str, Any]) -> str:
    """Return today's reading. The first one of the Hong Kong day is kept."""
    stored = _cached_text(table)
    if stored is not None:
        return stored
    weekday = board_hk.as_hkt(board_hk.now_hkt()).weekday()
    rows = build(_facts(table, settings), goals=_goals(settings), weekday=weekday)
    text = render(rows)
    _remember(table, text, rows)
    return text


def present(table: Any, review: dict[str, Any]) -> dict[str, Any]:
    """Fill a stored review that was compiled before the scoreboard existed.

    The stored snapshot is not written. A review that already has the text is
    left as it is.
    """
    if not isinstance(review, dict) or str(review.get("scoreboard") or "").strip():
        return review
    try:
        import board_store

        text = for_pack(table, board_store.load_settings(table))
    except Exception:
        return review
    shown = {**review, "scoreboard": text}
    try:
        import board_review

        shown["digestHtml"] = board_review.render_digest_html(shown)
    except Exception:
        return shown
    return shown


def goals_from(raw: Any) -> dict[str, Any]:
    """Goals worth storing. Completeness stays a fraction from 0 to 1."""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for key in _GOAL_IDS:
        if key not in raw:
            continue
        number = _goal_number(key, raw.get(key))
        if number is not None:
            out[key] = number
    return out


def _goals(settings: dict[str, Any]) -> dict[str, Any]:
    """Qualified partnerships and founder minutes already have a setting. The rest stay unset."""
    import board_phase2
    import board_targets

    goals: dict[str, Any] = {
        "qualified": board_targets.weekly_target(settings),
        "founderMinutes": board_phase2.minutes_cap(settings),
    }
    for key, value in goals_from(settings.get("goals")).items():
        goals[key] = value
    return goals


def _facts(table: Any, settings: dict[str, Any]) -> dict[str, Any]:
    del settings
    facts: dict[str, Any] = {}
    sessions = _call(lambda: _sessions(table))
    if sessions is not None:
        facts["sessions"] = sessions
    conversions = _call(lambda: _conversions(table))
    if conversions is not None:
        facts["conversions"] = conversions
    listings, completeness = _call(lambda: _listings(table)) or (None, None)
    if listings is not None:
        facts["listings"] = listings
    if completeness is not None:
        facts["completeness"] = completeness
    qualified = _call(lambda: _qualified(table))
    if qualified is not None:
        facts["qualified"] = qualified
    published, reach = _call(lambda: _content(table)) or (None, None)
    if published is not None:
        facts["published"] = published
    if reach is not None:
        facts["reach"] = reach
    minutes = _call(lambda: _founder_minutes(table))
    if minutes is not None:
        facts["founderMinutes"] = minutes
    search = _call(lambda: _search(table))
    if search is not None:
        clicks, urls = search
        if clicks is not None:
            facts["searchClicks"] = clicks
        if urls is not None:
            facts["sitemapUrls"] = urls
    return facts


def _search(table: Any) -> tuple[Any, Any] | None:
    import board_search

    if not board_search.configured():
        return None
    return board_search.cached_totals(table)


def _sessions(table: Any) -> int | None:
    import board_store
    import board_web

    return _total(table, board_store, board_web.SESSIONS_CACHE, "sessions")


def _conversions(table: Any) -> int | None:
    """``keyEvents`` only. ``eventCount`` counts every event, including page views."""
    import board_store
    import board_web

    return _total(table, board_store, board_web.CONVERSIONS_CACHE, "keyEvents")


def _total(table: Any, store: Any, name: str, field: str) -> int | None:
    hit = store.get_cache(table, name)
    payload = hit.get("payload") if isinstance(hit, dict) else None
    if not isinstance(payload, dict):
        return None
    total = 0
    seen = False
    for prop in payload.get("properties") or []:
        if not isinstance(prop, dict):
            continue
        totals = _mapping(prop.get("totals"))
        raw = totals.get(field)
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            total += int(raw)
            seen = True
    return total if seen else None


def _listings(table: Any) -> tuple[int | None, float | None]:
    import board_product

    hit = board_product.cached_catalog_health(table)
    if not hit.get("cached"):
        return None, None
    activities = 0
    scores: list[float] = []
    for row in hit.get("rows") or []:
        if not isinstance(row, dict):
            continue
        activities += _whole(row.get("activities")) or 0
        score = _as_float(row.get("completeness"))
        if score is not None:
            scores.append(score)
    average = sum(scores) / len(scores) if scores else None
    return activities, average


def _qualified(table: Any) -> int:
    import board_targets

    return board_targets.qualified_marked_this_week(table)


def _content(table: Any) -> tuple[int | None, int | None]:
    import board_store

    start, today = _window()
    published = 0
    reach = 0.0
    seen = False
    for row in board_store.list_content(table, "published", limit=400):
        when = _day(str(row.get("publishedAt") or ""))
        if not when or when < start or when > today:
            continue
        published += 1
        metrics = _mapping(_mapping(row.get("performance")).get("metrics"))
        raw = metrics.get("reach")
        if raw is None:
            raw = metrics.get("post_media_view")
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            reach += float(raw)
            seen = True
    return published, (int(reach) if seen else None)


def _founder_minutes(table: Any) -> int:
    """Minutes finished this week, from ``doneAt`` and from repeating history."""
    import board_calendar

    start, today = _week()
    used = 0
    for item in board_calendar.list_items(table):
        minutes = _whole(item.get("minutes")) or 0
        if (
            item.get("repeat") == "none"
            and item.get("status") == "done"
            and _in(str(item.get("doneAt") or ""), start, today)
        ):
            used += minutes
        for row in item.get("history") or []:
            if isinstance(row, dict) and row.get("outcome") == "done" and _in(str(row.get("at") or ""), start, today):
                used += minutes
    return used


def _week() -> tuple[str, str]:
    today = date.fromisoformat(board_hk.today_hkt())
    return (today - timedelta(days=today.weekday())).isoformat(), today.isoformat()


def _window() -> tuple[str, str]:
    """Same span GA4 calls ``7daysAgo`` through today."""
    today = date.fromisoformat(board_hk.today_hkt())
    return (today - timedelta(days=7)).isoformat(), today.isoformat()


def _in(stamp: str, start: str, today: str) -> bool:
    day = _day(stamp)
    return bool(day) and start <= day <= today


def _day(stamp: str) -> str:
    import board_calendar

    return board_calendar._hkt_day(stamp)  # noqa: SLF001


def _cached_text(table: Any) -> str | None:
    import board_store

    hit = _call(lambda: board_store.get_cache(table, f"scoreboard:{board_hk.today_hkt()}"))
    payload = hit.get("payload") if isinstance(hit, dict) else None
    if not isinstance(payload, dict):
        return None
    rows = payload.get("rows")
    if not isinstance(rows, list) or not rows:
        return None
    ids = [row.get("id") for row in rows if isinstance(row, dict)]
    if ids != [metric_id for metric_id, _label, _weekly in _METRICS]:
        return None
    text = payload.get("text")
    if isinstance(text, str) and text.strip():
        return text
    return render([row for row in rows if isinstance(row, dict)])


def _remember(table: Any, text: str, rows: list[dict[str, Any]]) -> None:
    import board_store

    try:
        board_store.put_cache(
            table,
            f"scoreboard:{board_hk.today_hkt()}",
            {"text": text, "rows": rows},
            ttl_seconds=21 * 86400,
        )
    except Exception:
        return


def _stock_pace(actual: Any, target: int | float | None) -> str:
    """A running total against its target. The day of the week does not move it."""
    if actual is None:
        return "unread"
    if target is None:
        return "no target"
    number = _as_float(actual)
    goal = _as_float(target)
    if number is None or goal is None:
        return "unread"
    if goal <= 0:
        return "off"
    return "met" if number >= goal else "below target"


def _pace(actual: Any, target: int | float | None, *, weekly: bool, weekday: int) -> str:
    if actual is None:
        return "unread"
    if target is None:
        return "no target"
    if isinstance(target, (int, float)) and not isinstance(target, bool) and target <= 0:
        return "off"
    number = _as_float(actual)
    if number is None or not isinstance(target, (int, float)):
        return "unread"
    if number >= float(target):
        return "met"
    if not weekly:
        return "behind"
    import board_targets

    bar = board_targets.pace_bar(int(target), weekday)
    return "on pace" if number >= bar else "behind"


def _cap_pace(actual: Any, target: int | float | None) -> str:
    if actual is None:
        return "unread"
    if target is None:
        return "no cap"
    number = _whole(actual)
    cap = _whole(target)
    if number is None or cap is None:
        return "unread"
    return "over cap" if number > cap else "inside cap"


def _cap_line(row: dict[str, Any]) -> str:
    label = str(row.get("label") or "")
    actual = row.get("actual")
    shown = "unread" if actual is None else str(_whole(actual) if _whole(actual) is not None else actual)
    cap = _whole(row.get("target"))
    if cap is None:
        return f"{label}: {shown}. Cap: none."
    number = _whole(actual)
    if row.get("pace") == "over cap" and number is not None:
        return f"{label}: {shown}. Cap: {cap}. Over by {number - cap}."
    if row.get("pace") == "inside cap" and number is not None:
        return f"{label}: {shown}. Cap: {cap}. Room: {cap - number}."
    return f"{label}: {shown}. Cap: {cap}. Pace: {row.get('pace') or 'unread'}."


def _of(row: dict[str, Any]) -> bool:
    return (
        row.get("actual") is not None
        and row.get("target") not in (None, 0)
        and row.get("pace") in ("behind", "on pace", "met")
    )


def _pair(row: dict[str, Any]) -> str:
    return f"{_shown(row['id'], row.get('actual'))} of {_shown(row['id'], row.get('target'))}"


def _shown(metric_id: str, value: Any) -> str:
    if metric_id == "completeness" and isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{round(float(value) * 100)}%"
    return str(value)


def _goal_number(metric_id: str, value: Any) -> int | float | None:
    if metric_id == "completeness":
        return _fraction(value)
    return _target(value)


def _fraction(value: Any) -> float | None:
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number < 0 or number > 1:
        return None
    return number


def _target(value: Any) -> int | None:
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _whole(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _call(fn: Any) -> Any:
    try:
        return fn()
    except Exception:
        return None
