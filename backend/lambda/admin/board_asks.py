"""Founder answers, and what silence does with an ask.

Yes on a decision ask creates the task or releases the held action. No
on a decision ask marks it waiting on the founder. A fact ask records
the answer and does not create a task. The answer route is owner-only.
"""

from __future__ import annotations

from typing import Any

import board_store
from http_common import _audit, _json_response, _parse_json_body

_FOUNDER = frozenset({"founder", "owner", "none", ""})
_YES = frozenset({"yes", "y", "go ahead"})
_NO = frozenset({"no", "n", "hold"})


def raise_facts(table: Any, missing: list[str]) -> None:
    """One fact ask per unknown, until three asks are open."""
    import board_founder

    rows = []
    for text in missing:
        assumption = "the board does not have this, and does not assume a figure"
        ask = text if text.endswith("?") else text
        rows.append(
            {
                "ask": ask,
                "kind": "fact",
                "actionClass": "fact",
                "recommendation": "Use the assumption until the founder answers.",
                "assumption": assumption,
                "silence": board_founder.ASK_AGAIN,
                "minutes": 5,
                "line": board_founder.fact_line(board_founder.due_in_48h()[0], assumption, ask),
            }
        )
    if rows:
        board_founder.remember(table, rows)


def release(table: Any, row: dict[str, Any]) -> None:
    """Create the task, or release the held action the ask names."""
    action_id = str(row.get("actionId") or "")
    assignee = ""
    if action_id:
        action = board_store.get_action(table, action_id)
        if action:
            board_store.put_action(
                table,
                {**action, "waitingOn": "", "releasedAt": board_store.now_iso(), "updatedAt": board_store.now_iso()},
            )
            assignee = str(action.get("assignee") or "")
            if assignee in _FOUNDER:
                return
    _create_task(table, assignee or "coo", row, action_id)


def hold_action(table: Any, row: dict[str, Any]) -> None:
    action_id = str(row.get("actionId") or "")
    if not action_id:
        return
    action = board_store.get_action(table, action_id)
    if not action:
        return
    board_store.put_action(table, {**action, "waitingOn": "founder", "updatedAt": board_store.now_iso()})


def answer(table: Any, ask_id: str, text: str) -> dict[str, Any] | None:
    import board_founder

    rows = board_founder._load_asks(table)  # noqa: SLF001
    found = None
    for row in rows:
        if str(row.get("id") or "") != ask_id:
            continue
        if str(row.get("status") or "") == "answered":
            return {**row, "duplicate": True}
        word = text.strip().lower()
        row["answer"] = text[:1000]
        row["answeredAt"] = board_store.now_iso()
        row["status"] = "answered"
        decision = str(row.get("kind") or "decision") != "fact"
        if word in _YES and decision:
            release(table, row)
            row["applied"] = "went ahead"
        elif word in _NO and decision:
            hold_action(table, row)
            row["applied"] = "held"
        else:
            row["applied"] = "answered"
        found = row
        break
    if found is None:
        return None
    board_founder._save_asks(table, rows)  # noqa: SLF001
    _clear_review(table, ask_id)
    return found


def handle(event: dict[str, Any], method: str, rest: list[str], user_sub: str | None) -> dict[str, Any] | None:
    """``GET /asks`` and ``POST /asks/{id}/answer``. None when this is not the asks head."""
    if not rest or rest[0] != "asks":
        return None
    table = board_store.records_table()
    if method == "GET" and len(rest) == 1:
        import board_founder

        return _json_response(200, {"asks": board_founder.open_asks(table)})
    if method == "POST" and len(rest) == 3 and rest[2] == "answer":
        body = _parse_json_body(event)
        if not isinstance(body, dict):
            return _json_response(400, {"message": "body must be an object"})
        raw = body.get("answer")
        if raw is None:
            raw = body.get("text")
        if not isinstance(raw, str) or not raw.strip():
            return _json_response(400, {"message": "answer must be yes, no, or a line of text"})
        saved = answer(table, rest[1], raw.strip())
        if saved is None:
            return _json_response(404, {"message": "Ask not found"})
        if saved.get("duplicate"):
            return _json_response(409, {"message": "This ask is already answered"})
        _audit(user_sub, "BOARD_ASK_ANSWER", rest[1], event)
        return _json_response(200, {"ask": saved})
    return _json_response(404, {"message": "Not found"})


def _create_task(table: Any, assignee: str, row: dict[str, Any], action_id: str) -> None:
    try:
        import board_staff

        settings = board_store.load_settings(table)
        if not board_staff.enabled(settings):
            return
        board_staff.create_task(
            table,
            settings,
            assignee=assignee or "coo",
            origin="minutes",
            brief=str(row.get("ask") or "Founder ask")[:4000],
            deliverable_type="markdown",
            action_id=action_id or None,
            created_by="board",
        )
    except Exception:
        return


def _clear_review(table: Any, ask_id: str) -> None:
    """Take the answered ask off today's snapshot so the console does not keep showing it."""
    import board_hk

    review = board_store.get_review_snapshot(table, board_hk.today_hkt())
    if not isinstance(review, dict):
        return
    rows = review.get("openAsks")
    if not isinstance(rows, list):
        return
    kept = [item for item in rows if not isinstance(item, dict) or str(item.get("id") or "") != ask_id]
    if len(kept) == len(rows):
        return
    board_store.put_review_snapshot(table, board_hk.today_hkt(), {**review, "openAsks": kept})
