"""Actions carried through three meetings leave the agenda.

The chair turns each one into an ask, a task with an owner and a date, or
a close with a reason. Waiting on the founder is not carried again.
"""

from __future__ import annotations

from typing import Any

import board_store

CARRIED_LIMIT = 3


def carried_count(action: dict[str, Any]) -> int:
    return len(action.get("reaffirmedByMeetingIds") or [])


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


def covered(table: Any, minutes: dict[str, Any]) -> bool:
    """False when a stuck item has no ask, no tasked owner and date, and no close."""
    for action in stuck_open(table):
        if not _resolved(minutes, action):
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


def _resolved(minutes: dict[str, Any], action: dict[str, Any]) -> bool:
    aid = str(action.get("actionId") or "")
    for ask in minutes.get("founderAsks") or []:
        if not isinstance(ask, dict):
            continue
        if str(ask.get("actionId") or "") == aid:
            return True
    for row in minutes.get("actions") or []:
        if not isinstance(row, dict):
            continue
        same = str(row.get("sameAs") or row.get("existingActionId") or "")
        if same != aid:
            continue
        if str(row.get("outcome") or "") == "close" and (row.get("closeReason") or row.get("detail")):
            return True
        assignee = str(row.get("assignee") or "")
        if assignee and assignee not in ("founder", "owner", "none") and row.get("dueInDays"):
            return True
    return False
