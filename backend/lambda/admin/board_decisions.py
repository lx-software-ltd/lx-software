"""Decisions a ``siutindei-board-full`` key may make.

The paths are not on the owner-only list in ``board_public_api.write_blocked``.
``POST …/approvals/{id}/approve`` stays owner-only. A key must send a note
when it approves, returns, or cancels.
"""

from __future__ import annotations

from typing import Any

import board_catalog_focus
import board_staff
import board_store
import board_tools
from board_tools_core import InvalidArgumentsError
from contract_constants import BOARD_MAX_APPROVAL_NOTE_LEN, BOARD_MAX_UPDATE_LEN
from http_common import _audit, _json_response, _parse_json_body

_CATALOG_FIELDS = frozenset({"microBatchEnabled", "autoImport", "addFocusAreas", "focusAreas"})
_TASK_ACTIONS = frozenset({"accept", "return", "cancel"})


def _is_key_actor(user_sub: str | None) -> bool:
    return str(user_sub or "").startswith("apikey:")


def _body(event: dict[str, Any]) -> dict[str, Any] | None:
    parsed = _parse_json_body(event)
    return parsed if isinstance(parsed, dict) else None


def _note(body: dict[str, Any]) -> str | None:
    raw = body.get("note")
    if raw is None or raw == "":
        raw = body.get("notes")
    if raw is None:
        raw = ""
    if not isinstance(raw, str):
        return None
    return raw.strip()


def _record(table: Any, user_sub: str | None, text: str) -> None:
    who = user_sub or "owner"
    prefix = "Full scope" if _is_key_actor(user_sub) else "Owner"
    board_store.add_update(
        table,
        text=f"{prefix} {who} {text}"[:BOARD_MAX_UPDATE_LEN],
        owner_sub=user_sub,
        kind="system",
    )


def review(table: Any) -> dict[str, Any]:
    """The digest address. The overview still hides it without ``siutindei-pii``."""
    stored = board_store.load_settings(table).get("review") or {}
    return _json_response(
        200,
        {
            "review": {
                "digestTo": str(stored.get("digestTo") or ""),
                "digestHourHkt": stored.get("digestHourHkt"),
                "sampleSize": stored.get("sampleSize"),
            }
        },
    )


def approve(event: dict[str, Any], approval_id: str, user_sub: str | None) -> dict[str, Any]:
    if not user_sub:
        return _json_response(400, {"message": "Missing sub claim"})
    body = _body(event)
    if body is None:
        return _json_response(400, {"message": "body must be an object"})
    note = _note(body)
    if note is None:
        return _json_response(400, {"message": "note must be a string"})
    if len(note) > BOARD_MAX_APPROVAL_NOTE_LEN:
        return _json_response(400, {"message": f"note must be at most {BOARD_MAX_APPROVAL_NOTE_LEN} characters"})
    if _is_key_actor(user_sub) and not note:
        return _json_response(400, {"message": "note is required"})
    table = board_store.records_table()
    settings = board_store.load_settings(table)
    try:
        decided = board_tools.decide_approval(
            table,
            settings,
            approval_id,
            approve=True,
            owner_sub=user_sub,
            note=note,
        )
    except LookupError as exc:
        return _json_response(404, {"message": str(exc)})
    except InvalidArgumentsError as exc:
        return _json_response(400, {"message": str(exc)})
    except ValueError as exc:
        return _json_response(409, {"message": str(exc)})
    _record(table, user_sub, f"approved {approval_id}: {note}".strip())
    _audit(user_sub, "BOARD_DECISION_APPROVE", approval_id, event)
    return _json_response(200, {"approval": board_tools.public_approval(decided)})


def _area_id(token: str) -> str:
    text = str(token or "").strip().lower()
    if not text:
        raise ValueError("focus area is empty")
    for row in board_catalog_focus.areas():
        names = {
            str(row.get("id") or "").lower(),
            str(row.get("name") or "").lower(),
            str(row.get("nameZh") or "").lower(),
        }
        names.update(str(alias).lower() for alias in (row.get("aliases") or []))
        if text in names:
            return str(row["id"])
    raise ValueError(f"unknown catalog area: {str(token)[:40]}")


def _area_list(raw: Any, *, field: str) -> list[str]:
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{field} needs at least one area")
    ids: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            raise ValueError(f"{field} entries must be area names")
        aid = _area_id(item)
        if aid not in ids:
            ids.append(aid)
    return ids


def _catalog_checked(body: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(body) - _CATALOG_FIELDS)
    if unknown:
        raise ValueError("unknown field: " + ", ".join(unknown))
    if not body:
        raise ValueError("nothing to change")
    if "focusAreas" in body and "addFocusAreas" in body:
        raise ValueError("send focusAreas or addFocusAreas, not both")
    checked: dict[str, Any] = {}
    if "microBatchEnabled" in body:
        if not isinstance(body["microBatchEnabled"], bool):
            raise ValueError("microBatchEnabled must be true or false")
        checked["microBatchEnabled"] = body["microBatchEnabled"]
    if "autoImport" in body:
        if body["autoImport"] is not False:
            raise ValueError("autoImport can only be switched off")
        checked["autoImport"] = False
    if "focusAreas" in body:
        checked["focusAreas"] = _area_list(body["focusAreas"], field="focusAreas")
    if "addFocusAreas" in body:
        adding = _area_list(body["addFocusAreas"], field="addFocusAreas")
        merged = list(board_catalog_focus.focus_area_ids(settings))
        for aid in adding:
            if aid not in merged:
                merged.append(aid)
        if merged != list(board_catalog_focus.focus_area_ids(settings)):
            checked["focusAreas"] = merged
    if not checked:
        raise ValueError("nothing to change")
    return checked


def _apply_catalog(current: dict[str, Any], checked: dict[str, Any]) -> dict[str, Any]:
    catalog = dict(current.get("catalog") or {})
    if "microBatchEnabled" in checked:
        catalog["microBatchEnabled"] = checked["microBatchEnabled"]
    if "autoImport" in checked:
        catalog["autoImport"] = False
    if "focusAreas" in checked:
        catalog["focusAreas"] = checked["focusAreas"]
    current["catalog"] = board_store.normalize_catalog_config(catalog, strict=True)
    return current


def _catalog_view(settings: dict[str, Any]) -> dict[str, Any]:
    catalog = settings.get("catalog") or {}
    return {
        "microBatchEnabled": bool(catalog.get("microBatchEnabled")),
        "autoImport": bool(catalog.get("autoImport")),
        "focusAreas": board_catalog_focus.focus_area_ids(settings),
    }


def catalog(event: dict[str, Any], user_sub: str | None) -> dict[str, Any]:
    body = _body(event)
    if body is None:
        return _json_response(400, {"message": "body must be an object"})
    table = board_store.records_table()
    settings = board_store.load_settings(table)
    try:
        checked = _catalog_checked(body, settings)
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    try:
        saved = board_store.save_settings_retry(table, lambda current: _apply_catalog(current, checked))
    except board_store.SettingsConflict:
        return _json_response(409, {"message": "settings were updated by someone else"})
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    summary = ", ".join(f"{key}={checked[key]}" for key in checked)
    _record(table, user_sub, f"set {summary}")
    _audit(user_sub, "BOARD_DECISION_CATALOG", ",".join(checked), event)
    return _json_response(200, {"changed": sorted(checked), "catalog": _catalog_view(saved)})


def task(event: dict[str, Any], task_id: str, user_sub: str | None) -> dict[str, Any]:
    body = _body(event)
    if body is None:
        return _json_response(400, {"message": "body must be an object"})
    action = body.get("action")
    if action not in _TASK_ACTIONS:
        return _json_response(400, {"message": "action must be accept, return, or cancel"})
    note = _note(body)
    if note is None:
        return _json_response(400, {"message": "note must be a string"})
    if len(note) > BOARD_MAX_APPROVAL_NOTE_LEN:
        return _json_response(400, {"message": f"note must be at most {BOARD_MAX_APPROVAL_NOTE_LEN} characters"})
    if action in ("return", "cancel") and _is_key_actor(user_sub) and not note:
        return _json_response(400, {"message": "note is required"})
    table = board_store.records_table()
    settings = board_store.load_settings(table)
    if not board_staff.enabled(settings):
        return _json_response(409, {"message": "Staff is disabled"})
    try:
        if action == "cancel":
            updated = board_staff.cancel_task(table, task_id, user_sub or "", reason=note)
        else:
            updated = board_staff.owner_review(table, settings, task_id, action, note, user_sub or "")
    except board_staff.StaffError as exc:
        message = str(exc)
        if exc.code == "not_found" or "not found" in message.lower():
            return _json_response(404, {"message": message})
        if exc.code == "conflict":
            return _json_response(409, {"message": message})
        return _json_response(400, {"message": message})
    _record(table, user_sub, f"{action} task {task_id}: {note}".strip().rstrip(":"))
    _audit(user_sub, "BOARD_DECISION_TASK", task_id, event)
    return _json_response(200, {"task": board_staff.public_task(updated)})


def handle(event: dict[str, Any], method: str, rest: list[str], user_sub: str | None) -> dict[str, Any]:
    table = board_store.records_table()
    if rest == ["review"] and method == "GET":
        return review(table)
    if method == "POST" and len(rest) == 2 and rest[0] == "approvals":
        return approve(event, rest[1], user_sub)
    if rest == ["catalog"] and method == "POST":
        return catalog(event, user_sub)
    if method == "POST" and len(rest) == 2 and rest[0] == "tasks":
        return task(event, rest[1], user_sub)
    from http_common import method_not_allowed, not_found

    if rest[:1] in (["review"], ["approvals"], ["catalog"], ["tasks"]):
        return method_not_allowed()
    return not_found()
