"""Load the planned activities and add each id once.

A deleted seed row stays deleted: its id remains on the marker.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import board_calendar
import board_store
from board_calendar_rules import CREATE_FIELDS, CalendarError

_PATH = Path(__file__).resolve().parent / "board_data" / "founder_calendar_seed.json"


@lru_cache(maxsize=1)
def _document() -> dict[str, Any]:
    try:
        raw = json.loads(_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CalendarError(500, "The calendar seed file could not be read") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        raise CalendarError(500, "The calendar seed file could not be read")
    return raw


def reload_for_tests() -> None:
    _document.cache_clear()


def items() -> list[dict[str, Any]]:
    rows = []
    seen: set[str] = set()
    for raw in _document()["items"]:
        if not isinstance(raw, dict):
            raise CalendarError(500, "The calendar seed file could not be read")
        item_id = str(raw.get("id") or "")
        if item_id in seen:
            raise CalendarError(500, "The calendar seed file could not be read")
        seen.add(item_id)
        body = {key: raw[key] for key in CREATE_FIELDS if key in raw}
        body["itemId"] = item_id
        if raw.get("dateDerived") and body.get("source"):
            source = str(body["source"])
            if "date suggested" not in source:
                body["source"] = f"{source} · date suggested"
        rows.append(body)
    return rows


def version() -> int:
    return int(_document().get("version") or 1)


def pending_view(table: Any) -> dict[str, int]:
    try:
        planned = {str(row["itemId"]) for row in items()}
    except CalendarError:
        return {"version": 0, "pending": 0}
    applied = set(board_calendar.seed_state(table)["appliedIds"])
    return {"version": version(), "pending": len(planned - applied)}


def apply(table: Any, actor: str) -> dict[str, Any]:
    planned = items()
    state = board_calendar.seed_state(table)
    applied = set(state["appliedIds"])
    fresh = [row for row in planned if str(row["itemId"]) not in applied]
    if len(board_calendar.list_items(table)) + len(fresh) > 500:
        raise CalendarError(409, "The calendar holds 500 activities. Delete one before adding another.")
    added = 0
    skipped = 0
    for body in fresh:
        item_id = str(body["itemId"])
        try:
            board_calendar.create_item(table, body, added_by="seed", require_minutes=False)
            added += 1
        except CalendarError as exc:
            if exc.status != 409 or "already in use" not in exc.message:
                raise
            skipped += 1
        applied.add(item_id)
    board_calendar.save_seed_state(
        table,
        {
            "version": version(),
            "appliedIds": sorted(applied),
            "appliedAt": board_store.now_iso(),
            "appliedBy": actor,
        },
    )
    return {"added": added, "skipped": skipped, "version": version()}
