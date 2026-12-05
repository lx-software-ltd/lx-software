"""HTTP for the founder's calendar. The owner and a full-scope key share these routes."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs

import board_calendar
import board_calendar_seed
import board_store
from board_calendar_rules import CalendarError
from contract_constants import BOARD_MAX_UPDATE_LEN
from http_common import _audit, _json_response, _parse_json_body, method_not_allowed


def _actor(user_sub: str | None) -> str:
    sub = str(user_sub or "")
    if sub.startswith("apikey:"):
        return sub
    return "owner"


def handle(event: dict[str, Any], method: str, rest: list[str], user_sub: str | None) -> dict[str, Any]:
    try:
        return _dispatch(event, method, rest, user_sub)
    except CalendarError as exc:
        return _json_response(exc.status, {"message": exc.message})


def _dispatch(event: dict[str, Any], method: str, rest: list[str], user_sub: str | None) -> dict[str, Any]:
    table = board_store.records_table()
    actor = _actor(user_sub)
    if not rest:
        if method == "GET":
            return _json_response(200, _list(table, event))
        if method == "POST":
            item = board_calendar.create_item(table, _body(event), added_by=actor)
            _audit(user_sub, "BOARD_CALENDAR_CREATE", item["itemId"], event)
            return _json_response(201, {"item": item})
        return method_not_allowed()
    if rest == ["seed"]:
        if method != "POST":
            return method_not_allowed()
        result = board_calendar_seed.apply(table, actor)
        board_store.add_update(
            table,
            text=f"Calendar seed {actor} added {result['added']}, skipped {result['skipped']}"[:BOARD_MAX_UPDATE_LEN],
            owner_sub=user_sub,
            kind="system",
        )
        _audit(user_sub, "BOARD_CALENDAR_SEED", str(result["version"]), event)
        return _json_response(200, result)
    if len(rest) != 1:
        return _json_response(404, {"message": "Not found"})
    item_id = rest[0]
    if method == "GET":
        found = board_calendar.get_item(table, item_id)
        if found is None:
            return _json_response(404, {"message": "Activity not found"})
        view = board_calendar.list_view(table, status="all")
        match = next((row for row in view["items"] if row["itemId"] == item_id), None)
        return _json_response(200, {"item": match or found})
    if method == "PUT":
        item = board_calendar.update_item(table, item_id, _body(event), actor=actor)
        _audit(user_sub, "BOARD_CALENDAR_UPDATE", item_id, event)
        return _json_response(200, {"item": item})
    if method == "DELETE":
        board_calendar.delete_item(table, item_id)
        _audit(user_sub, "BOARD_CALENDAR_DELETE", item_id, event)
        return _json_response(200, {"deleted": True, "itemId": item_id})
    return method_not_allowed()


def _body(event: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_json_body(event)
    if not isinstance(parsed, dict):
        raise CalendarError(400, "body must be an object")
    return parsed


def _list(table: Any, event: dict[str, Any]) -> dict[str, Any]:
    params = parse_qs(event.get("rawQueryString") or "", keep_blank_values=True)

    def one(name: str) -> str:
        values = params.get(name) or []
        return str(values[0]) if values else ""

    view = board_calendar.list_view(
        table,
        status=one("status") or "all",
        date_from=one("from"),
        date_to=one("to"),
        category=one("category"),
        persona=one("persona"),
        seed=board_calendar_seed.pending_view(table),
    )
    return view
