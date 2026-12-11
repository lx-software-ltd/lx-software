"""Actions carried through three meetings leave the agenda.

The chair turns each one into an ask, a task with an owner and a date, or
a close with a reason. Waiting on the founder is not carried again.
"""

from __future__ import annotations

from typing import Any

import board_store

CARRIED_LIMIT = 3


def carried_count(action: dict[str, Any]) -> int:
    """Meetings carried with no change of state. A lifetime reaffirmation count is not this."""
    try:
        return int(action.get("carriedUnchanged") or 0)
    except (TypeError, ValueError):
        return 0


def is_stuck(action: dict[str, Any]) -> bool:
    if str(action.get("status") or "") != "open":
        return False
    if str(action.get("waitingOn") or "") == "founder":
        return False
    return carried_count(action) >= CARRIED_LIMIT


def offered(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Open actions the agenda may still discuss."""
    return [
        action
        for action in actions
        if str(action.get("status") or "") == "open"
        and str(action.get("waitingOn") or "") != "founder"
        and not is_stuck(action)
    ]


def stuck_open(table: Any) -> list[dict[str, Any]]:
    return [action for action in board_store.list_actions(table) if is_stuck(action)]


def stuck_lines(table: Any) -> str:
    rows = stuck_open(table)
    if not rows:
        return ""
    return "; ".join(
        f"{action.get('actionId')} {action.get('title')} (carried {carried_count(action)} meetings)"
        for action in rows[:8]
    )


def agenda_notes(table: Any) -> list[str]:
    text = stuck_lines(table)
    if not text:
        return []
    return ["These actions are stuck and are not agenda items: " + text]


def without(table: Any, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop agenda items that repeat a stuck title. Words in the prompt are not the filter."""
    import board_actions

    stuck = stuck_open(table)
    if not stuck:
        return items
    kept = []
    for item in items:
        title = str(item.get("title") or "")
        if any(board_actions.repeats(title, str(action.get("title") or ""), "board", "board") for action in stuck):
            continue
        kept.append(item)
    return kept


def retry_text(table: Any) -> str:
    lines = [
        "These actions are stuck. Each one needs an ask that names its actionId and fits in the three open asks, "
        "outcome task with an assignee and dueInDays, or outcome close with a reason. "
        "Repeating the title does not clear it. A task clears it only when the staff task is created:",
    ]
    for action in stuck_open(table):
        lines.append(f"- {action.get('title')} id {action.get('actionId')}")
    return "\n".join(lines)


def covered(table: Any, minutes: dict[str, Any]) -> bool:
    """False when a stuck item has no ask, no tasked owner and date, and no close."""
    for action in stuck_open(table):
        if not _resolved(table, minutes, action):
            return False
    return True


def annotate(table: Any, minutes: dict[str, Any]) -> None:
    by_id = {str(action.get("actionId")): action for action in board_store.list_actions(table)}
    for row in minutes.get("actions") or []:
        if not isinstance(row, dict):
            continue
        same = str(row.get("sameAs") or row.get("existingActionId") or "")
        prior = by_id.get(same)
        count = carried_count(prior) if prior else 0
        if count:
            row["carried"] = count


def _resolved(table: Any, minutes: dict[str, Any], action: dict[str, Any]) -> bool:
    aid = str(action.get("actionId") or "")
    for ask in minutes.get("founderAsks") or []:
        if not isinstance(ask, dict):
            continue
        if _ask_kept(table, ask, aid):
            return True
    for row in minutes.get("actions") or []:
        if not isinstance(row, dict):
            continue
        same = str(row.get("sameAs") or row.get("existingActionId") or "")
        if same != aid:
            continue
        if str(row.get("outcome") or "") == "close" and (
            row.get("closeReason") or row.get("reason") or row.get("detail")
        ):
            return True
        if str(row.get("outcome") or "") == "task" and _task_lands(table, row):
            return True
    return False


def _task_lands(table: Any, row: dict[str, Any]) -> bool:
    """A task covers a stuck item only when staff will actually create it."""
    import board_actions
    import board_staff

    if not board_actions.task_ready(row):
        return False
    try:
        settings = board_store.load_settings(table)
    except Exception:
        return False
    return board_staff.enabled(settings)


def _ask_kept(table: Any, ask: dict[str, Any], action_id: str) -> bool:
    """An ask the three-ask cap would drop does not cover the stuck item."""
    if str(ask.get("actionId") or "") != action_id:
        return False
    import board_actions
    import board_founder

    rows = board_founder.open_asks(table)
    text = str(ask.get("ask") or "")
    replaces = str(ask.get("replaces") or "")
    if replaces and any(str(row.get("id") or "") == replaces for row in rows):
        return True
    if any(board_actions.repeats(text, str(row.get("ask") or ""), "founder", "founder") for row in rows):
        return True
    return len(rows) < 3
