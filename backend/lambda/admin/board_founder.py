"""Founder asks and the weekly minute cap.

Silence means go ahead only for work that can be undone and that nobody
outside sees: a draft, an internal task, a catalog correction that cites an
official source, or an issue labelled board. An already approved template
runs under its hold. Everything else, including outreach, posts, spending,
production and anything in the founder's name, does nothing and is asked again.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

import board_hk
import board_phase2

GO_AHEAD = "go ahead"
HOLD = "hold"
ASK_AGAIN = "do nothing and ask again"
_MAX_ASKS = 3
_QUOTE = re.compile(r"""["']([^"']{8,180})["']""")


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
    if approved_template:
        return HOLD
    blob = f"{kind} {text} {labels}".lower()
    if kind == "catalog" or "catalog correction" in blob:
        return GO_AHEAD if str(source or "").strip() else ASK_AGAIN
    if kind == "issue" or blob.startswith("issue"):
        labelled = "board" in labels.lower() or "labelled board" in blob or "label:board" in blob
        return GO_AHEAD if labelled else ASK_AGAIN
    if kind in {"draft", "internal"} or "internal task" in blob:
        return GO_AHEAD
    if kind == "draft" or blob.startswith("draft"):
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
        kind = str(row.get("kind") or "")
        source = str(row.get("source") or "")
        labels = str(row.get("labels") or "")
        silence = str(row.get("silence") or "").strip().lower()
        if silence not in {GO_AHEAD, HOLD, ASK_AGAIN}:
            silence = silence_for(
                ask,
                kind,
                source=source,
                labels=labels,
                approved_template=bool(row.get("approvedTemplate")),
            )
        raw_minutes = row.get("minutes")
        try:
            minutes = int(raw_minutes) if raw_minutes is not None else 15
        except (TypeError, ValueError):
            minutes = 15
        due = str(row.get("due") or due_label)[:80]
        out.append(
            {
                "ask": ask,
                "recommendation": str(row.get("recommendation") or "")[:400],
                "silence": silence,
                "due": due,
                "dueAt": str(row.get("dueAt") or due_at),
                "minutes": max(0, min(600, minutes)),
                "line": silence_line(due, silence, ask),
            }
        )
        if len(out) >= _MAX_ASKS:
            break
    return out


def fit(items: list[dict[str, Any]], cap: int | None) -> dict[str, Any]:
    """Keep the soonest items that fit. What does not fit is listed, not queued."""
    ranked = sorted(
        items, key=lambda item: (str(item.get("due") or item.get("dueDate") or "9999"), str(item.get("title") or ""))
    )
    if cap is None:
        used = sum(int(item.get("minutes") or 0) for item in ranked)
        return {"cap": None, "kept": ranked, "cut": [], "used": used}
    kept: list[dict[str, Any]] = []
    cut: list[dict[str, Any]] = []
    used = 0
    for item in ranked:
        minutes = max(0, int(item.get("minutes") or 0))
        if used + minutes <= cap:
            kept.append(item)
            used += minutes
        else:
            cut.append(item)
    return {"cap": cap, "kept": kept, "cut": cut, "used": used}


def calendar_cut_lines(items: list[dict[str, Any]], cap: int | None) -> list[str]:
    plan = fit(
        [
            {
                "title": item.get("title") or "",
                "minutes": int(item.get("minutes") or 0),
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

    day_items = []
    try:
        for item in board_calendar.list_items(table):
            if str(item.get("status") or "") != "open":
                continue
            day_items.append(
                {
                    "title": item.get("title") or "",
                    "minutes": int(item.get("minutes") or 0),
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
                "minutes": int(ask.get("minutes") or 0),
                "due": str(ask.get("dueAt") or "")[:10],
                "kind": "ask",
            }
        )
    plan = fit(day_items, board_phase2.minutes_cap(settings))
    plan["cutTitles"] = [str(item.get("title") or "") for item in plan["cut"]]
    return plan
