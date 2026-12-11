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
from datetime import datetime, timedelta, timezone
from typing import Any

import board_hk
import board_phase2
import board_store
from board_week import fit

GO_AHEAD = "go ahead"
HOLD = "hold"
ASK_AGAIN = "do nothing and ask again"
_MAX_ASKS = 3
_ASKS = "founder-asks"
_DEFAULT_MINUTES = 15
_OUTSIDE = re.compile(
    r"\b(send|email|e-mail|post|publish|spend|pay|invoice|production|deploy|outreach|"
    r"organiser|organizer|schools?|founder'?s name|remove|delete)\b|take down",
    re.I,
)
_OUTSIDE_CLASS = frozenset({"send", "publish", "spend", "remove", "production"})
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


def due_in_48h(now: datetime | None = None) -> tuple[str, str]:
    """48 hours after the ask is raised, moved to 18:00. Weekends count."""
    local = board_hk.as_hkt(now or board_hk.now_hkt())
    target = local + timedelta(hours=48)
    at_18 = target.replace(hour=18, minute=0, second=0, microsecond=0)
    if target > at_18:
        at_18 = at_18 + timedelta(days=1)
    return at_18.strftime("%Y-%m-%d 18:00"), board_hk.to_iso(at_18)


def resolve_silence(text: str, action_class: str = "") -> str:
    """The class list refuses an outside-facing go-ahead. The word check is the second guard."""
    if str(action_class or "") in _OUTSIDE_CLASS:
        return ASK_AGAIN
    return silence_for(text)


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


def fact_line(due: str, assumption: str, ask: str) -> str:
    return f"Silence by {due}: the board assumes {assumption}. {ask}"


def asks_from(raw: dict[str, Any] | None, *, now: datetime | None = None) -> list[dict[str, Any]]:
    body = raw if isinstance(raw, dict) else {}
    rows = body.get("founderAsks")
    if not isinstance(rows, list) or not rows:
        rows = [{"ask": item} for item in body.get("questionsForOwner") or [] if isinstance(item, str)]
    due_label, due_at = due_in_48h(now)
    out: list[dict[str, Any]] = []
    for row in rows:
        if isinstance(row, str):
            row = {"ask": row}
        if not isinstance(row, dict):
            continue
        ask = str(row.get("ask") or row.get("text") or "").strip()[:400]
        if not ask:
            continue
        kind = str(row.get("kind") or "decision").strip().lower()
        if kind not in ("decision", "fact"):
            kind = "decision"
        action_class = str(row.get("actionClass") or "")[:40]
        silence = resolve_silence(ask, action_class)
        raw_minutes = row.get("minutes")
        try:
            minutes = int(str(raw_minutes)) if raw_minutes not in (None, "") else _DEFAULT_MINUTES
        except (TypeError, ValueError):
            minutes = _DEFAULT_MINUTES
        if minutes <= 0:
            minutes = _DEFAULT_MINUTES
        due = str(row.get("due") or due_label)[:80]
        assumption = str(row.get("assumption") or "the board does not have this, and does not assume a figure")[:300]
        line = fact_line(due, assumption, ask) if kind == "fact" else silence_line(due, silence, ask)
        out.append(
            {
                "ask": ask,
                "kind": kind,
                "actionClass": action_class,
                "recommendation": str(row.get("recommendation") or "")[:400],
                "assumption": assumption if kind == "fact" else "",
                "silence": silence,
                "due": due,
                "dueAt": str(row.get("dueAt") or due_at),
                "minutes": max(1, min(600, minutes)),
                "replaces": str(row.get("replaces") or "")[:40],
                "actionId": str(row.get("actionId") or "")[:40],
                "line": line,
            }
        )
        if len(out) >= _MAX_ASKS:
            break
    return out


def week_cut_titles(table: Any) -> list[str]:
    plan = week_plan(table, board_store.load_settings(table), [])
    return [str(title) for title in (plan.get("cutTitles") or [])][:8]


def week_lists(table: Any) -> dict[str, Any]:
    """Cut titles, the overdue third list, and items that still need an estimate."""
    plan = week_plan(table, board_store.load_settings(table), [])
    return {
        "weekCut": [str(title) for title in (plan.get("cutTitles") or [])][:8],
        "overdueGiveDate": [str(title) for title in (plan.get("overdueTitles") or [])][:12],
        "needsEstimate": [str(title) for title in (plan.get("needsTitles") or [])][:12],
    }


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


def week_plan(
    table: Any, settings: dict[str, Any], asks: list[dict[str, Any]], *, queue_estimates: bool = False
) -> dict[str, Any]:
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
    plan["overdueTitles"] = [str(item.get("title") or "") for item in plan.get("overdue") or []]
    plan["needsTitles"] = [str(item.get("title") or "") for item in plan.get("needsEstimate") or []]
    if queue_estimates:
        _queue_estimates(table)
    return plan


def _queue_estimates(table: Any) -> None:
    """One staff task estimates the items that have no minutes. The founder can correct them."""
    if board_store.get_cache(table, "calendar-estimate"):
        return
    try:
        import board_calendar

        missing = [
            item
            for item in board_calendar.list_items(table)
            if str(item.get("status") or "") == "open" and not int(item.get("minutes") or 0)
        ]
    except Exception:
        return
    if not missing:
        return
    try:
        import board_staff

        settings = board_store.load_settings(table)
        if not board_staff.enabled(settings):
            return
        titles = "; ".join(str(item.get("title") or item.get("itemId")) for item in missing[:40])
        board_staff.create_task(
            table,
            settings,
            assignee="coo",
            origin="minutes",
            brief=f"Estimate minutes for these calendar items: {titles}",
            deliverable_type="markdown",
            created_by="board",
        )
    except Exception:
        return
    board_store.put_cache(table, "calendar-estimate", {"queued": True}, ttl_seconds=14 * 86400)


def _load_asks(table: Any) -> list[dict[str, Any]]:
    hit = board_store.get_cache(table, _ASKS)
    payload = hit.get("payload") if isinstance(hit, dict) else None
    rows = payload.get("asks") if isinstance(payload, dict) else None
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _save_asks(table: Any, rows: list[dict[str, Any]]) -> None:
    board_store.put_cache(table, _ASKS, {"asks": rows[-40:]}, ttl_seconds=21 * 86400)


def _is_open(row: dict[str, Any]) -> bool:
    return not row.get("applied") and str(row.get("status") or "open") == "open"


def _settled_recently(rows: list[dict[str, Any]], text: str, same: Any) -> bool:
    """An ask answered or applied in the last 14 days is not raised again."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=14)
    for row in rows:
        if _is_open(row) or str(row.get("kind") or "") != "fact":
            continue
        raw = str(row.get("answeredAt") or row.get("appliedAt") or "")
        try:
            when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if when < cutoff:
            continue
        if same(text, str(row.get("ask") or ""), "founder", "founder"):
            return True
    return False


def remember(table: Any, asks: list[dict[str, Any]]) -> None:
    """A paraphrase updates the open ask. A fourth open ask is refused. ``replaces`` swaps one."""
    if not asks:
        return
    import board_actions

    rows = _load_asks(table)
    for ask in asks:
        text = str(ask.get("ask") or "")
        if not text:
            continue
        match = _match_open(rows, ask, text, board_actions.repeats)
        if match is not None:
            if not _is_open(match):
                continue
            match["ask"] = text
            if str(match.get("kind") or "") == "fact":
                if ask.get("assumption"):
                    match["assumption"] = ask.get("assumption")
                match["line"] = fact_line(
                    str(match.get("due") or ask.get("due") or ""),
                    str(match.get("assumption") or ""),
                    text,
                )
            else:
                if ask.get("recommendation"):
                    match["recommendation"] = ask.get("recommendation")
                match["line"] = silence_line(
                    str(match.get("due") or ask.get("due") or ""),
                    str(match.get("silence") or ask.get("silence") or ASK_AGAIN),
                    text,
                )
            continue
        if _settled_recently(rows, text, board_actions.repeats):
            continue
        if len([row for row in rows if _is_open(row)]) >= _MAX_ASKS:
            continue
        due_label, due_at = due_in_48h()
        rows.append(
            {
                **ask,
                "id": str(ask.get("id") or board_store.new_id()),
                "status": "open",
                "owner": "founder",
                "due": ask.get("due") or due_label,
                "dueAt": ask.get("dueAt") or due_at,
            }
        )
    _save_asks(table, rows)


def _match_open(rows: list[dict[str, Any]], ask: dict[str, Any], text: str, repeats: Any) -> dict[str, Any] | None:
    replaces = str(ask.get("replaces") or "")
    if replaces:
        for row in rows:
            if str(row.get("id") or "") == replaces:
                return row
    for row in rows:
        if not _is_open(row):
            continue
        if repeats(text, str(row.get("ask") or ""), "founder", "founder"):
            return row
    return None


def open_asks(table: Any) -> list[dict[str, Any]]:
    return [row for row in _load_asks(table) if _is_open(row)]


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
        if str(row.get("kind") or "") == "fact":
            assumption = str(row.get("assumption") or "the board does not have this, and does not assume a figure")
            row["status"] = "applied"
            row["applied"] = "assumed"
            row["answer"] = assumption
            row["appliedAt"] = now_iso
            row["line"] = fact_line(str(row.get("due") or ""), assumption, str(row.get("ask") or ""))
            board_store.append_decision_log(
                table,
                [
                    {
                        "date": now_iso[:10],
                        "text": f"Silence passed and the board assumed: {assumption}",
                        "proposedBy": "board",
                    }
                ],
            )
            changed = True
            continue
        silence = resolve_silence(str(row.get("ask") or ""), str(row.get("actionClass") or ""))
        row["silence"] = silence
        row["line"] = silence_line(str(row.get("due") or ""), silence, str(row.get("ask") or ""))
        if silence == ASK_AGAIN:
            label, due_at = due_in_48h(moment + timedelta(minutes=1))
            if _due_passed(due_at, moment):
                label, due_at = due_in_48h(moment + timedelta(days=1))
            row["due"] = label
            row["dueAt"] = due_at
            row["askedAgain"] = int(row.get("askedAgain") or 0) + 1
            row["line"] = silence_line(label, ASK_AGAIN, str(row.get("ask") or ""))
        else:
            if silence == GO_AHEAD:
                import board_asks

                board_asks.release(table, row)
            elif silence == HOLD:
                import board_asks

                board_asks.hold_action(table, row)
            row["status"] = "applied"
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
