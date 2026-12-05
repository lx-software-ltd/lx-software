"""Guards on staff_assign, and closing a task when an inbound reply is rejected."""

from __future__ import annotations

import re
from typing import Any

_NO_SEAT_TOOL = re.compile(
    r"facebook group|fb group|mum groups|xiaohongshu|小紅書|小红书",
    re.I,
)
# The seat has to show up. Mentioning an in-person session is not that.
_IN_PERSON = re.compile(
    r"\b(?:attend|host|visit|meet|go)\b(?:\s+\S+){0,6}\s+in[ -]person\b|in[ -]person\s+(?:visit|meeting|meetup)\b",
    re.I,
)
_DRAFT = re.compile(r"\b(?:draft|prepare|write|compose|outline)\b", re.I)
_NEEDS_OP = (
    (re.compile(r"success metric:.{0,180}\bpublish", re.I | re.S), "content_publish"),
    (re.compile(r"done looks like:.{0,180}\b(send|email)\b", re.I | re.S), "mail_send"),
    (re.compile(r"success metric:.{0,180}\brepl(y|ied)\b", re.I | re.S), "meta_reply_dm"),
)
_INBOUND_REPLY_OPS = frozenset({"meta_reply_dm", "meta_reply_whatsapp", "meta_reply_comment", "mail_reply"})
_LEAVE = "This action needs a step no seat can take. Leave it in the minutes for the founder."


def refuse(ctx: Any, args: dict[str, Any]) -> str | None:
    """None when the assignment may proceed."""
    import board_store
    from contract_constants import BOARD_STAFF_MAX_RUNNING_TASKS_DEFAULT

    cap = int((ctx.settings.get("staff") or {}).get("maxRunningTasks") or BOARD_STAFF_MAX_RUNNING_TASKS_DEFAULT)
    running = len([t for t in board_store.list_tasks(ctx.table, "running") if t.get("status") == "running"])
    reviewing = len([t for t in board_store.list_tasks(ctx.table, "review") if t.get("status") == "review"])
    if running + reviewing >= cap * 2:
        return "queue full"
    if str(getattr(ctx, "kind", "") or "") != "meeting":
        return None
    brief = str(args.get("brief") or "")
    if _NO_SEAT_TOOL.search(brief) or _IN_PERSON.search(brief):
        return _LEAVE
    offered = _offered(ctx, str(args.get("assignee") or ""))
    for pattern, op_name in _NEEDS_OP:
        match = pattern.search(brief)
        if match and not _DRAFT.search(match.group(0)) and op_name not in offered:
            return _LEAVE
    return None


def rejected_inbound(table: Any, task: dict[str, Any], approval: dict[str, Any]) -> bool:
    """Close the task when the founder rejects an inbound reply. True when closed."""
    if str(approval.get("status") or "") != "rejected":
        return False
    if str(approval.get("op") or "") not in _INBOUND_REPLY_OPS:
        return False
    if str(task.get("origin") or "") != "event":
        return False
    import board_staff

    note = str(approval.get("note") or "").strip()
    reason = "Founder rejected the reply."
    if note:
        reason = f"{reason} {note}"
    board_staff.cancel_task(
        table,
        str(task.get("taskId") or ""),
        "board_staff:rejected_reply",
        reason=reason[:300],
    )
    return True


def _offered(ctx: Any, assignee: str) -> set[str]:
    import board_personas
    import board_staff
    import board_tools

    roster = board_staff.seats_by_id(ctx.table, ctx.settings)
    seat = roster.get(assignee) or {}
    if seat:
        persona = str(seat.get("reportsTo") or "")
        seat_id = assignee
    elif board_personas.is_persona_id(assignee):
        persona = assignee
        seat_id = ""
    else:
        persona = str(getattr(ctx, "persona_id", "") or "")
        seat_id = ""
    return {
        op.name
        for op, _level in board_tools.available_ops(
            ctx.settings,
            persona,
            context="task",
            seat_id=seat_id,
            seats_by_id=roster,
        )
    }
