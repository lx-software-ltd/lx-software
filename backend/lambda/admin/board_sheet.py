"""The fact-sheet text a stand-up speaker actually reads.

Each block is printed only when the pack holds that fact. An explicit
``unknowns`` list is printed once, under "Unknown to the board", and raised
as fact asks. The stand-up does not fill that list. A fact the pack cannot
hold is a fact ask the chair writes. Missing metrics are left out.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

SHEET_CAP = 12_000


def _map(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _rows(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, dict)]


def _title(row: dict[str, Any]) -> str:
    return " ".join(str(row.get("title") or row.get("summary") or row.get("brief") or "").split())[:120]


def _hours_since(stamp: Any) -> str:
    raw = str(stamp or "")
    if not raw:
        return ""
    try:
        when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    hours = max(0, int((datetime.now(timezone.utc) - when).total_seconds() // 3600))
    return f"{hours}h"


def unknowns(sheet: dict[str, Any]) -> list[str]:
    """Facts recorded as unknown. Missing metrics are left out, not asked."""
    raw = sheet.get("unknowns")
    if not isinstance(raw, list):
        return []
    missing = []
    for item in raw:
        text = str(item).strip()
        if text and not text.startswith("---"):
            missing.append(text[:300])
    return missing[:6]


def evidence_line(action: dict[str, Any]) -> str:
    title = _title(action) or "Open action"
    owner = str(action.get("assignee") or action.get("persona") or "founder")
    changed = str(action.get("statusChangedAt") or action.get("updatedAt") or "unknown")
    done = str(action.get("note") or "").strip() or "nothing recorded"
    try:
        carried = int(action.get("carriedUnchanged") or 0)
    except (TypeError, ValueError):
        carried = 0
    suffix = f" Carried {carried} meetings." if carried else ""
    return f"Evidence: {title} — owner {owner}, last state change {changed}, last done {done}.{suffix}"


def render(sheet: dict[str, Any]) -> str:
    flags = _map(sheet.get("signals"))
    aws = _map(sheet.get("aws"))
    try:
        spent = float(aws.get("totalUsd") or 0)
    except (TypeError, ValueError):
        spent = 0.0
    try:
        cap = float(sheet.get("toolsCapHkd") or 2000)
    except (TypeError, ValueError):
        cap = 2000.0
    try:
        rate = float(sheet.get("usdToHkd") or 7.8)
    except (TypeError, ValueError):
        rate = 7.8
    lines = ["FACT SHEET"]
    scoreboard = str(sheet.get("scoreboard") or "").strip()
    if scoreboard:
        lines.append("SCOREBOARD")
        lines.append(scoreboard)
    lines.append(
        "Cost over cap: "
        + ("yes" if flags.get("costOverCap") else "no")
        + ". Security finding: "
        + ("yes" if flags.get("securityFinding") else "no")
        + "."
    )
    if aws:
        lines.append(f"AWS last month USD {spent:.2f} (HKD {spent * rate:.0f}) against a HKD {cap:.0f} tools cap.")
    web = _map(sheet.get("web"))
    if scoreboard and web.get("users") is not None:
        lines.append(f"Web last 7 days: {web.get('users', 0)} users.")
    elif not scoreboard and (web.get("sessions") is not None or web.get("users") is not None):
        lines.append(f"Web last 7 days: {web.get('sessions', 0)} sessions, {web.get('users', 0)} users.")
    delivered = [_title(row) for row in _rows(sheet.get("staffDelivered")) if _title(row)]
    if delivered:
        lines.append("Staff delivered since the last meeting: " + "; ".join(delivered[:8]) + ".")
    inflight = [_title(row) for row in _rows(sheet.get("staffInFlight")) if _title(row)]
    if inflight:
        lines.append("Staff in flight: " + "; ".join(inflight[:8]) + ".")
    meta = _map(sheet.get("meta"))
    if meta.get("reach") is not None or meta.get("published") is not None:
        lines.append(f"Content published: {meta.get('published', 0)}. Reach: {meta.get('reach', 'not on the pack')}.")
    outreach = _map(sheet.get("outreach"))
    if outreach:
        lines.append(f"Outreach sent {outreach.get('sent', 0)}, replied {outreach.get('replied', 0)}.")
    approvals = _rows(sheet.get("pendingApprovals"))
    if approvals:
        bits = []
        for row in approvals[:8]:
            label = _title(row) or "Approval"
            age = _hours_since(row.get("createdAt"))
            bits.append(f"{label} ({age})" if age else label)
        lines.append("Pending approvals: " + "; ".join(bits) + ".")
    calendar = _map(sheet.get("founderCalendar"))
    kept = [str(item) for item in calendar.get("kept") or [] if str(item).strip()]
    if kept:
        lines.append("Founder kept this week: " + "; ".join(kept[:8]) + ".")
    elif calendar.get("text"):
        body = [
            line.strip()
            for line in str(calendar.get("text")).splitlines()
            if line.strip() and not line.strip().startswith("---")
        ]
        if body:
            lines.append("Founder calendar: " + body[0][:200])
    mail = _map(sheet.get("mail"))
    if mail.get("unreadCount") is not None or mail.get("threadCount") is not None:
        lines.append(f"Mail threads waiting: {mail.get('unreadCount', 0)} unread of {mail.get('threadCount', 0)}.")
    actions = _rows(sheet.get("openActions"))
    if actions:
        lines.append("Open actions:")
        lines.extend(evidence_line(row) for row in actions[:12])
    missing = unknowns(sheet)
    if missing:
        lines.append("Unknown to the board:")
        lines.extend(f"- {item}" for item in missing)
    return "\n".join(lines)[:SHEET_CAP]


def answer_lines(table: Any) -> list[str]:
    """Founder answers to fact asks, shown for 14 days."""
    import board_founder

    cutoff = datetime.now(timezone.utc) - timedelta(days=14)
    lines: list[str] = []
    for row in board_founder._load_asks(table):  # noqa: SLF001
        if str(row.get("kind") or "") != "fact" or not row.get("answer"):
            continue
        raw = str(row.get("answeredAt") or "")
        try:
            when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if when < cutoff:
            continue
        lines.append(f"Founder answer: {row.get('ask')} — {row.get('answer')}")
    return lines[:6]
