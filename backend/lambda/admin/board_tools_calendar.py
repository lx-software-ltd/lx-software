"""Board tools for the founder's calendar.

A persona may list every row, add a row, and edit a row they added.
Marking done and deleting stay with the founder. A board note is stored
apart from the founder's note.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import board_actions
import board_calendar
from board_calendar_rules import CATEGORIES, MAX_BOARD_NOTE, CalendarError, checked_note
from board_hk import as_hkt, today_hkt
from board_tools_core import REASON_PARAM, ToolContext, ToolOp, _obj, _str_param, _summ

_ADD_PER_DAY = 5
_OPEN_PERSONA = 40
_LIST_CAP = 60


def _today() -> date:
    return date.fromisoformat(today_hkt())


def _hkt_day(stamp: str) -> str:
    if len(stamp) < 11:
        return stamp[:10]
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return stamp[:10]
    return as_hkt(parsed).date().isoformat()


def _error(exc: CalendarError) -> dict[str, str]:
    return {"error": exc.message}


def _list(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    try:
        view = board_calendar.list_view(
            ctx.table,
            status=str(args.get("status") or "open"),
            date_from=str(args.get("from") or ""),
            date_to=str(args.get("to") or ""),
            category=str(args.get("category") or ""),
            persona=str(args.get("persona") or ""),
        )
    except CalendarError as exc:
        return _error(exc)
    items = [
        {
            "itemId": item["itemId"],
            "title": item["title"],
            "detail": item["detail"][:300],
            "dueDate": item["dueDate"],
            "dueTime": item["dueTime"],
            "dueKind": item["dueKind"],
            "startDate": item["startDate"],
            "repeat": item["repeat"],
            "category": item["category"],
            "persona": item["persona"],
            "status": item["status"],
            "bucket": item["bucket"],
            "addedBy": item["addedBy"],
            "source": item["source"][:120],
        }
        for item in view["items"][:_LIST_CAP]
    ]
    return {"today": view["today"], "count": len(view["items"]), "counts": view["counts"], "items": items}


def _within_year(due_text: str) -> str | None:
    try:
        due = date.fromisoformat(due_text)
    except ValueError:
        return "dueDate must be YYYY-MM-DD"
    today = _today()
    if due < today or due > today + timedelta(days=365):
        return "dueDate must be from today through one year ahead"
    return None


def _add(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    title = " ".join(str(args.get("title") or "").split())
    window = _within_year(str(args.get("dueDate") or ""))
    if window:
        return {"error": window}
    rows = board_calendar.list_items(ctx.table)
    for item in rows:
        if item["status"] != "open":
            continue
        if board_actions.similarity(title, item["title"]) >= board_actions.SIMILARITY_THRESHOLD:
            return {"error": f"An open activity already covers this: '{item['title']}'."}
    who = f"persona:{ctx.persona_id}"
    today = today_hkt()
    added_today = sum(1 for item in rows if item["addedBy"] == who and _hkt_day(item["createdAt"]) == today)
    if added_today >= _ADD_PER_DAY:
        return {"error": "You can add 5 activities a day. Ask the founder to add more."}
    open_persona = sum(1 for item in rows if item["status"] == "open" and str(item["addedBy"]).startswith("persona:"))
    if open_persona >= _OPEN_PERSONA:
        return {"error": "40 activities from the board are still open. Finish or dismiss some first."}
    body = {
        "title": title,
        "detail": str(args.get("detail") or ""),
        "dueDate": str(args.get("dueDate") or ""),
        "dueTime": str(args.get("dueTime") or ""),
        "dueKind": str(args.get("dueKind") or "by"),
        "category": str(args.get("category") or "other"),
        "persona": ctx.persona_id,
        "minutes": args.get("minutes") or 0,
        "source": "board",
    }
    try:
        item = board_calendar.create_item(ctx.table, body, added_by=who)
    except CalendarError as exc:
        return _error(exc)
    return {"ok": True, "itemId": item["itemId"], "title": item["title"], "dueDate": item["dueDate"]}


def _author(ctx: ToolContext) -> str:
    return f"persona:{ctx.persona_id}"


def _update(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    item_id = str(args.get("itemId") or "").strip()
    current = board_calendar.get_item(ctx.table, item_id) if item_id else None
    if current is None:
        return {"error": f"Activity {item_id or '(missing id)'} not found"}
    if str(args.get("status") or "") == "done":
        return {"error": "The founder ticks an activity off. Add a note instead."}
    edit_keys = (
        "title",
        "detail",
        "dueDate",
        "dueTime",
        "dueKind",
        "startDate",
        "repeat",
        "repeatUntil",
        "category",
        "minutes",
        "status",
    )
    editing = any(key in args and args.get(key) not in (None, "") for key in edit_keys)
    author = _author(ctx)
    if editing and current["addedBy"] != author:
        if str(current["addedBy"]).startswith("persona:"):
            return {"error": "You can add a note. Only the persona who added this activity can change it."}
        return {"error": "You can add a note. Only the founder changes an activity they added."}
    if (
        args.get("status") == "open"
        and current["status"] == "done"
        and not str(current.get("doneBy") or "").startswith("persona:")
    ):
        return {"error": "The founder ticked this off. You cannot reopen it."}
    patch: dict[str, Any] = {}
    for key in edit_keys:
        if key in args and args.get(key) not in (None, ""):
            patch[key] = args[key]
    note_text = ""
    raw_note = args.get("note")
    if isinstance(raw_note, str) and raw_note.strip():
        try:
            note_text = checked_note(raw_note, limit=MAX_BOARD_NOTE)
        except CalendarError as exc:
            return _error(exc)
    if not patch and not note_text:
        return {"error": "Nothing to change. Pass a note, or edit an activity you added."}
    try:
        item = current
        if patch:
            item = board_calendar.update_item(ctx.table, item_id, patch, actor=author)
        if note_text:
            item = board_calendar.append_board_note(ctx.table, item_id, note_text, actor=author)
    except CalendarError as exc:
        return _error(exc)
    return {
        "ok": True,
        "itemId": item["itemId"],
        "status": item["status"],
        "dueDate": item["dueDate"],
        "note": item["note"],
        "boardNotes": item["boardNotes"],
    }


def ops() -> list[ToolOp]:
    return [
        ToolOp(
            name="board_calendar_list",
            tool_id="board",
            kind="read",
            description="List the founder's calendar: what they have to do, on or by which date, and who added it.",
            parameters=_obj(
                {
                    "status": _str_param(
                        "open (default), done, dismissed or all.", enum=["open", "done", "dismissed", "all"]
                    ),
                    "from": _str_param("Optional first due date, YYYY-MM-DD.", max_len=10),
                    "to": _str_param("Optional last due date, YYYY-MM-DD.", max_len=10),
                    "category": _str_param("Optional category.", enum=list(CATEGORIES)),
                    "persona": _str_param("Optional topic owner (ceo, cfo, ...).", max_len=10),
                }
            ),
            run=_list,
            summarize=_summ("Listed the founder's calendar"),
        ),
        ToolOp(
            name="board_calendar_add",
            tool_id="board",
            kind="write",
            description=(
                "Add one activity for the founder. Check board_calendar_list first; a near-duplicate is rejected. "
                "You cannot mark it done. Minutes are required."
            ),
            parameters=_obj(
                {
                    "title": _str_param("Imperative, 3 to 140 characters. No email or phone.", max_len=140),
                    "detail": _str_param("What done looks like. No email or phone.", max_len=2000),
                    "dueDate": _str_param("Hong Kong date, YYYY-MM-DD, from today through one year.", max_len=10),
                    "dueTime": _str_param("Optional HH:MM.", max_len=5),
                    "dueKind": _str_param("on (that day) or by (deadline). Default by.", enum=["on", "by"]),
                    "category": _str_param(
                        "decide, approve, visit, pitch, community, publish, setup, event, review, other."
                    ),
                    "minutes": {
                        "type": "integer",
                        "description": "Minutes the founder spends, from 1 to 600.",
                        "minimum": 1,
                        "maximum": 600,
                    },
                    "reason": REASON_PARAM,
                },
                ["title", "detail", "dueDate", "minutes", "reason"],
            ),
            run=_add,
            summarize=_summ("Add to the founder's calendar: {title}"),
        ),
        ToolOp(
            name="board_calendar_update",
            tool_id="board",
            kind="write",
            description=(
                "Append a board note to any calendar row. The founder's note is left as they wrote it. "
                "On a row you added, you may also reschedule, edit, or dismiss it. You cannot mark it done, "
                "reopen a row the founder ticked, or delete it."
            ),
            parameters=_obj(
                {
                    "itemId": _str_param("Activity id from board_calendar_list.", max_len=64),
                    "note": _str_param("Note to append. No email or phone.", max_len=600),
                    "title": _str_param("New title, only for an activity the board added.", max_len=140),
                    "detail": _str_param("New detail, only for an activity the board added.", max_len=2000),
                    "dueDate": _str_param("New due date, YYYY-MM-DD.", max_len=10),
                    "status": _str_param(
                        "open or dismissed. done is refused: the founder ticks the row.",
                        enum=["open", "dismissed", "done"],
                    ),
                    "reason": REASON_PARAM,
                },
                ["itemId", "reason"],
            ),
            run=_update,
            summarize=_summ("Update calendar activity {itemId}"),
        ),
    ]
