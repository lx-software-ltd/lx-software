"""Founder asks and the weekly minute cap.

Silence is decided from the words of the ask, not from a label the chair
writes. Go ahead only for a draft, an internal task, a catalog correction
that cites an official source, or an issue labelled board. An already
approved template runs under its hold. Outreach, posts, spending, production
and anything in the founder's name do nothing and are asked again. When the
due time passes, that default is applied.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

import board_hk
import board_phase2
import board_store

GO_AHEAD = "go ahead"
HOLD = "hold"
ASK_AGAIN = "do nothing and ask again"
_MAX_ASKS = 3
_ASKS = "founder-asks"
_DEFAULT_MINUTES = 15
_OUTSIDE = re.compile(
    r"\b(send|email|e-mail|post|publish|spend|pay|invoice|production|deploy|outreach|"
    r"organiser|organizer|schools?|founder'?s name)\b",
    re.I,
)
_DRAFT = re.compile(r"\b(draft|internal task|internal note)\b", re.I)
_CATALOG = re.compile(r"\bcatalog\b", re.I)
_SOURCE = re.compile(r"https?://|official source", re.I)
_ISSUE = re.compile(r"\bissues?\b", re.I)
_BOARD_LABEL = re.compile(r"labelled board|labeled board|label:\s*board", re.I)
_TEMPLATE = re.compile(r"\bapproved template\b", re.I)


def next_friday_1800(now: datetime | None = None) -> tuple[str, str]:
    local = board_hk.as_hkt(now or board_hk.now_hkt())
    days = (4 - local.weekday()) % 7
    if days == 0 and (local.hour > 18 or (local.hour == 18 and local.minute > 0)):
        days = 7
    target = (local + timedelta(days=days)).replace(hour=18, minute=0, second=0, microsecond=0)
    return "Friday 18:00", board_hk.to_iso(target)


def silence_for(
    text: str,
    kind: str = "",
    *,
    source: str = "",
    labels: str = "",
    approved_template: bool = False,
) -> str:
    """Decide from the ask itself. ``kind``, ``source``, ``labels`` and the template flag are ignored."""
    del kind, source, labels, approved_template
    body = " ".join(str(text or "").split())
    if _OUTSIDE.search(body):
        return ASK_AGAIN
    if _TEMPLATE.search(body):
        return HOLD
    if _CATALOG.search(body) and _SOURCE.search(body):
        return GO_AHEAD
    if _ISSUE.search(body) and _BOARD_LABEL.search(body):
        return GO_AHEAD
    if _DRAFT.search(body):
        return GO_AHEAD
    return ASK_AGAIN


def silence_line(due: str, silence: str, ask: str) -> str:
    outcome = {
        GO_AHEAD: "the board goes ahead",
        HOLD: "the approved template runs under its hold",
        ASK_AGAIN: "nothing is sent",
    }.get(silence, "nothing is sent")
    return f"Silence by {due}: {outcome}. {ask}"


def asks_from(raw: dict[str, Any] | None, *, now: datetime | None = None) -> list[dict[str, Any]]:
    body = raw if isinstance(raw, dict) else {}
    rows = body.get("founderAsks")
    if not isinstance(rows, list) or not rows:
        rows = [{"ask": item} for item in body.get("questionsForOwner") or [] if isinstance(item, str)]
    due_label, due_at = next_friday_1800(now)
    out: list[dict[str, Any]] = []
    for row in rows:
        if isinstance(row, str):
            row = {"ask": row}
        if not isinstance(row, dict):
            continue
        ask = str(row.get("ask") or row.get("text") or "").strip()[:400]
        if not ask:
            continue
        silence = silence_for(ask)
        raw_minutes = row.get("minutes")
        try:
            minutes = int(str(raw_minutes)) if raw_minutes not in (None, "") else _DEFAULT_MINUTES
        except (TypeError, ValueError):
            minutes = _DEFAULT_MINUTES
        if minutes <= 0:
            minutes = _DEFAULT_MINUTES
        due = str(row.get("due") or due_label)[:80]
        out.append(
            {
                "ask": ask,
                "recommendation": str(row.get("recommendation") or "")[:400],
                "silence": silence,
                "due": due,
                "dueAt": str(row.get("dueAt") or due_at),
                "minutes": max(1, min(600, minutes)),
                "line": silence_line(due, silence, ask),
            }
        )
        if len(out) >= _MAX_ASKS:
            break
    return out


def _minutes(item: dict[str, Any]) -> int:
    raw = item.get("minutes")
    try:
        value = int(str(raw)) if raw not in (None, "") else 0
    except (TypeError, ValueError):
        value = 0
    return value if value > 0 else _DEFAULT_MINUTES


def _due_day(item: dict[str, Any]) -> str:
    return str(item.get("due") or item.get("dueDate") or "")[:10]


def _in_this_week(item: dict[str, Any], today: str) -> bool:
    """Overdue and undated items count. An item due after this week does not."""
    day = _due_day(item)
    if len(day) < 10:
        return True
    try:
        end = (date.fromisoformat(today) + timedelta(days=6)).isoformat()
    except ValueError:
        return True
    return day <= end


def fit(items: list[dict[str, Any]], cap: int | None, *, today: str | None = None) -> dict[str, Any]:
    """Keep this week's soonest items that fit. A missing estimate costs 15 minutes."""
    day = today or board_hk.today_hkt()
    ranked = sorted(
        (_with_minutes(item) for item in items if _in_this_week(item, day)),
        key=lambda item: (_due_day(item) or "9999", str(item.get("title") or "")),
    )
    if cap is None:
        used = sum(int(item.get("minutes") or 0) for item in ranked)
        return {"cap": None, "kept": ranked, "cut": [], "used": used}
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
    return {"cap": cap, "kept": kept, "cut": cut, "used": used}


def _with_minutes(item: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    out["minutes"] = _minutes(item)
    return out


def week_cut_titles(table: Any) -> list[str]:
    plan = week_plan(table, board_store.load_settings(table), [])
    return [str(title) for title in (plan.get("cutTitles") or [])][:8]


def calendar_cut_lines(items: list[dict[str, Any]], cap: int | None) -> list[str]:
    plan = fit(
        [
            {
                "title": item.get("title") or "",
                "minutes": item.get("minutes"),
                "due": item.get("dueDate") or "",
            }
            for item in items
            if str(item.get("status") or "") == "open"
        ],
        cap,
    )
    if not plan["cut"]:
        return []
    lines = ["Cut to fit the founder week:"]
    lines.extend(f"- {row['title']} ({row.get('minutes') or 0} min)" for row in plan["cut"][:8])
    return lines


def week_plan(table: Any, settings: dict[str, Any], asks: list[dict[str, Any]]) -> dict[str, Any]:
    import board_calendar

    remember(table, asks)
    apply_due(table)
    day_items = []
    try:
        for item in board_calendar.list_items(table):
            if str(item.get("status") or "") != "open":
                continue
            day_items.append(
                {
                    "title": item.get("title") or "",
                    "minutes": item.get("minutes"),
                    "due": item.get("dueDate") or "",
                    "kind": "calendar",
                }
            )
    except Exception:
        day_items = []
    for ask in asks:
        day_items.append(
            {
                "title": ask.get("ask") or "",
                "minutes": ask.get("minutes") or _DEFAULT_MINUTES,
                "due": str(ask.get("dueAt") or "")[:10],
                "kind": "ask",
            }
        )
    plan = fit(day_items, board_phase2.minutes_cap(settings))
    plan["cutTitles"] = [str(item.get("title") or "") for item in plan["cut"]]
    return plan


def _load_asks(table: Any) -> list[dict[str, Any]]:
    hit = board_store.get_cache(table, _ASKS)
    payload = hit.get("payload") if isinstance(hit, dict) else None
    rows = payload.get("asks") if isinstance(payload, dict) else None
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _save_asks(table: Any, rows: list[dict[str, Any]]) -> None:
    board_store.put_cache(table, _ASKS, {"asks": rows[-40:]}, ttl_seconds=21 * 86400)


def remember(table: Any, asks: list[dict[str, Any]]) -> None:
    if not asks:
        return
    by_ask = {str(row.get("ask")): row for row in _load_asks(table) if row.get("ask")}
    for ask in asks:
        key = str(ask.get("ask") or "")
        if not key:
            continue
        prev = by_ask.get(key) or {}
        if prev.get("applied"):
            continue
        merged = {**prev, **ask}
        if prev.get("askedAgain"):
            merged["askedAgain"] = prev["askedAgain"]
        by_ask[key] = merged
    _save_asks(table, list(by_ask.values()))


def open_asks(table: Any) -> list[dict[str, Any]]:
    return [row for row in _load_asks(table) if not row.get("applied")]


def pending_lines(rows: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for row in rows[:6]:
        prefix = "Asked again" if row.get("askedAgain") else "Open ask"
        lines.append(f"{prefix}: {row.get('line') or row.get('ask')}")
    return lines


def _due_passed(due: str, now: datetime) -> bool:
    if not due:
        return False
    try:
        when = datetime.fromisoformat(due.replace("Z", "+00:00"))
    except ValueError:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when <= now


def apply_due(table: Any, now: datetime | None = None) -> list[dict[str, Any]]:
    """Go ahead, hold, or ask again once the due time has passed."""
    moment = now or board_hk.now_hkt()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    now_iso = board_hk.to_iso(moment)
    rows = _load_asks(table)
    changed = False
    for row in rows:
        if row.get("applied") or not _due_passed(str(row.get("dueAt") or ""), moment):
            continue
        silence = silence_for(str(row.get("ask") or ""))
        row["silence"] = silence
        row["line"] = silence_line(str(row.get("due") or "Friday 18:00"), silence, str(row.get("ask") or ""))
        if silence == ASK_AGAIN:
            label, due_at = next_friday_1800(moment + timedelta(minutes=1))
            if _due_passed(due_at, moment):
                label, due_at = next_friday_1800(moment + timedelta(days=1))
            row["due"] = label
            row["dueAt"] = due_at
            row["askedAgain"] = int(row.get("askedAgain") or 0) + 1
            row["line"] = silence_line(label, ASK_AGAIN, str(row.get("ask") or ""))
        else:
            row["applied"] = "went ahead" if silence == GO_AHEAD else "template hold"
            row["appliedAt"] = now_iso
            verb = "went ahead" if silence == GO_AHEAD else "left the approved template on its hold"
            board_store.append_decision_log(
                table,
                [
                    {
                        "date": now_iso[:10],
                        "text": f"Silence passed and the board {verb}: {row.get('ask')}",
                        "proposedBy": "board",
                    }
                ],
            )
        changed = True
    if changed:
        _save_asks(table, rows)
    return rows
