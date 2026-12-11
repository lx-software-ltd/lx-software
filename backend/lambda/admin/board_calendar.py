"""Founder's calendar: one row per activity, including a repeating series."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from board_calendar_rules import (
    BUCKETS,
    CATEGORIES,
    CONTACT_MESSAGE,
    CREATE_FIELDS,
    DUE_KINDS,
    MAX_BOARD_NOTE,
    MAX_BOARD_NOTES,
    MAX_DETAIL,
    MAX_HISTORY,
    MAX_ITEMS,
    MAX_MINUTES,
    MAX_NOTE,
    MAX_SOURCE,
    MAX_TITLE,
    OCCURRENCE_FIELDS,
    REPEATS,
    STATUSES,
    UPDATE_FIELDS,
    CalendarError,
    bucket_for,
    check_item_id,
    checked_item,
    checked_note,
    monday_of,
    parse_date,
    reject_unknown,
    roll_forward,
)
from board_hk import as_hkt, today_hkt
from board_store import _get_state, _put_state, _query_all, _strip_keys, board_pk, new_id, now_iso  # noqa: SLF001
from botocore.exceptions import ClientError
from ddb_convert import _from_ddb_nested, _to_ddb_nested

_PK = "calendar"
_SEED_PK = "calendar-seed"
_CONTEXT_CAPS = {
    "overdue": 12,
    "today": 10,
    "underway": 8,
    "week": 15,
    "done": 10,
    "dismissed": 5,
}
_CONTEXT_LIMIT = 3000


def _key(item_id: str) -> dict[str, str]:
    return {"pk": board_pk(_PK), "sk": f"ITEM#{item_id}"}


def _blank(item: dict[str, Any]) -> dict[str, Any]:
    out = {
        "itemId": str(item.get("itemId") or ""),
        "title": str(item.get("title") or ""),
        "detail": str(item.get("detail") or ""),
        "dueDate": str(item.get("dueDate") or ""),
        "dueTime": str(item.get("dueTime") or ""),
        "dueKind": str(item.get("dueKind") or "by"),
        "startDate": str(item.get("startDate") or ""),
        "repeat": str(item.get("repeat") or "none"),
        "repeatUntil": str(item.get("repeatUntil") or ""),
        "repeatDay": int(item.get("repeatDay") or 0),
        "category": str(item.get("category") or "other"),
        "persona": str(item.get("persona") or ""),
        "minutes": int(item.get("minutes") or 0),
        "source": str(item.get("source") or ""),
        "note": str(item.get("note") or ""),
        "status": str(item.get("status") or "open"),
        "addedBy": str(item.get("addedBy") or ""),
        "createdAt": str(item.get("createdAt") or ""),
        "updatedAt": str(item.get("updatedAt") or ""),
        "updatedBy": str(item.get("updatedBy") or ""),
        "doneAt": str(item.get("doneAt") or ""),
        "doneBy": str(item.get("doneBy") or ""),
        "history": [dict(row) for row in item.get("history") or [] if isinstance(row, dict)],
        "boardNotes": [
            {"at": str(row.get("at") or ""), "by": str(row.get("by") or ""), "text": str(row.get("text") or "")}
            for row in item.get("boardNotes") or []
            if isinstance(row, dict)
        ],
    }
    return out


def _stored(item: dict[str, Any]) -> dict[str, Any]:
    """Drop empties. DynamoDB rejects empty strings."""
    out: dict[str, Any] = {}
    for key, value in item.items():
        if value in ("", None, 0) and key != "minutes":
            continue
        if key == "minutes" and not value:
            continue
        if key in ("history", "boardNotes") and not value:
            continue
        if key == "repeatDay" and not value:
            continue
        out[key] = value
    out["minutes"] = int(item.get("minutes") or 0)
    return out


def _put(table: Any, item: dict[str, Any], *, create: bool = False) -> None:
    kwargs: dict[str, Any] = {}
    if create:
        kwargs["ConditionExpression"] = "attribute_not_exists(pk)"
    try:
        table.put_item(Item={**_key(item["itemId"]), **_to_ddb_nested(_stored(item))}, **kwargs)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        if code == "ConditionalCheckFailedException":
            raise CalendarError(409, "itemId is already in use") from exc
        raise


def get_item(table: Any, item_id: str) -> dict[str, Any] | None:
    res = table.get_item(Key=_key(item_id))
    raw = res.get("Item") if isinstance(res, dict) else None
    if not raw:
        return None
    doc = _from_ddb_nested(_strip_keys(raw))
    return _blank(doc) if isinstance(doc, dict) else None


def list_items(table: Any) -> list[dict[str, Any]]:
    rows = _query_all(
        table,
        KeyConditionExpression="pk = :pk AND begins_with(sk, :prefix)",
        ExpressionAttributeValues={":pk": board_pk(_PK), ":prefix": "ITEM#"},
    )
    return [_blank(_strip_keys(row)) for row in rows]


def _with_bucket(item: dict[str, Any], today: date) -> dict[str, Any]:
    out = dict(item)
    out["bucket"] = bucket_for(item, today)
    return out


def _hkt_day(stamp: str) -> str:
    if len(stamp) < 10:
        return ""
    if len(stamp) == 10:
        return stamp
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return stamp[:10]
    return as_hkt(parsed).date().isoformat()


def counts_for(items: list[dict[str, Any]], today: date) -> dict[str, int]:
    counts = {name: 0 for name in ("open", *BUCKETS)}
    monday = monday_of(today).isoformat()
    done_this_week = 0
    for item in items:
        bucket = bucket_for(item, today)
        counts[bucket] = counts.get(bucket, 0) + 1
        if item["status"] == "open":
            counts["open"] += 1
        if item["repeat"] == "none" and item["status"] == "done" and _hkt_day(item["doneAt"]) >= monday:
            done_this_week += 1
        for row in item["history"]:
            if row.get("outcome") == "done" and _hkt_day(str(row.get("at") or "")) >= monday:
                done_this_week += 1
    counts["doneThisWeek"] = done_this_week
    return counts


def options_payload() -> dict[str, Any]:
    return {
        "categories": list(CATEGORIES),
        "repeats": list(REPEATS),
        "dueKinds": list(DUE_KINDS),
        "statuses": list(STATUSES),
        "limits": {
            "maxItems": MAX_ITEMS,
            "maxTitle": MAX_TITLE,
            "maxDetail": MAX_DETAIL,
            "maxNote": MAX_NOTE,
            "maxSource": MAX_SOURCE,
            "maxMinutes": MAX_MINUTES,
        },
    }


def _sort_key(item: dict[str, Any]) -> tuple[str, str, str]:
    return (item["dueDate"], item["dueTime"], item["title"])


def _week_lists(table: Any) -> dict[str, Any]:
    import board_founder

    return board_founder.week_lists(table)


def list_view(
    table: Any,
    *,
    status: str = "all",
    date_from: str = "",
    date_to: str = "",
    category: str = "",
    persona: str = "",
    today: date | None = None,
    seed: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if status not in ("all", *STATUSES):
        raise CalendarError(400, "status must be open, done, dismissed or all")
    start = parse_date(date_from, "from") if date_from else None
    end = parse_date(date_to, "to") if date_to else None
    if category and category not in CATEGORIES:
        raise CalendarError(400, "category is not recognised")
    day = today or date.fromisoformat(today_hkt())
    items = list_items(table)
    counts = counts_for(items, day)
    shown: list[dict[str, Any]] = []
    for item in items:
        if status != "all" and item["status"] != status:
            continue
        if category and item["category"] != category:
            continue
        if persona and item["persona"] != persona:
            continue
        span_start = item["startDate"] or item["dueDate"]
        if start is not None and item["dueDate"] < start.isoformat():
            continue
        if end is not None and span_start > end.isoformat():
            continue
        shown.append(_with_bucket(item, day))
    shown.sort(key=_sort_key)
    return {
        "today": day.isoformat(),
        "items": shown,
        "counts": counts,
        "seed": seed if seed is not None else {"version": 0, "pending": 0},
        "options": options_payload(),
        **_week_lists(table),
    }


def create_item(table: Any, body: dict[str, Any], *, added_by: str, require_minutes: bool = True) -> dict[str, Any]:
    reject_unknown(body, CREATE_FIELDS)
    if len(list_items(table)) >= MAX_ITEMS:
        raise CalendarError(409, "The calendar holds 500 activities. Delete one before adding another.")
    item_id = check_item_id(str(body["itemId"])) if body.get("itemId") else new_id()
    fields = checked_item(body, item_id=item_id, require_minutes=require_minutes)
    now = now_iso()
    doc = {
        **fields,
        "status": "open",
        "addedBy": added_by,
        "createdAt": now,
        "updatedAt": now,
        "updatedBy": added_by,
        "doneAt": "",
        "doneBy": "",
        "history": [],
    }
    _put(table, doc, create=True)
    return _with_bucket(_blank(doc), date.fromisoformat(today_hkt()))


def _touch(item: dict[str, Any], actor: str) -> None:
    item["updatedAt"] = now_iso()
    item["updatedBy"] = actor


def _close(item: dict[str, Any], actor: str) -> None:
    item["status"] = "done"
    item["doneAt"] = now_iso()
    item["doneBy"] = actor


def _reopen(item: dict[str, Any]) -> None:
    item["status"] = "open"
    item["doneAt"] = ""
    item["doneBy"] = ""


def _remember(item: dict[str, Any], occurrence: str, outcome: str, actor: str) -> None:
    history = list(item["history"])
    history.append({"occurrence": occurrence, "outcome": outcome, "at": now_iso(), "by": actor})
    item["history"] = history[-MAX_HISTORY:]


def _apply_occurrence(item: dict[str, Any], occurrence: str, actor: str, today: date) -> None:
    if occurrence not in ("done", "skip", "undo"):
        raise CalendarError(400, "occurrence must be done, skip or undo")
    if item["status"] == "dismissed" and occurrence in ("done", "skip"):
        raise CalendarError(400, "This activity is dismissed. Reopen it before ticking an occurrence.")
    if item["repeat"] != "none" and item["status"] == "done" and occurrence in ("done", "skip"):
        raise CalendarError(400, "This series has ended. Undo the last tick to bring it back.")
    if item["repeat"] == "none":
        if occurrence == "skip":
            raise CalendarError(400, "This activity does not repeat. Dismiss it if you will not do it.")
        if occurrence == "undo":
            if item["status"] != "done":
                raise CalendarError(400, "Nothing to undo.")
            _reopen(item)
            return
        if item["status"] != "done":
            _close(item, actor)
        return
    if occurrence == "undo":
        history = list(item["history"])
        if not history:
            raise CalendarError(400, "Nothing to undo.")
        last = history.pop()
        item["history"] = history
        item["dueDate"] = str(last.get("occurrence") or item["dueDate"])
        _reopen(item)
        return
    due = date.fromisoformat(item["dueDate"])
    until = date.fromisoformat(item["repeatUntil"]) if item["repeatUntil"] else None
    _remember(item, item["dueDate"], "done" if occurrence == "done" else "skipped", actor)
    nxt = roll_forward(due, item["repeat"], int(item["repeatDay"] or due.day), today, until)
    if nxt is None:
        _close(item, actor)
        return
    item["dueDate"] = nxt.isoformat()
    if item["repeat"] == "monthly":
        item["repeatDay"] = int(item["repeatDay"] or due.day)
    _reopen(item)


def _apply_status(item: dict[str, Any], status: str, actor: str) -> None:
    if status not in STATUSES:
        raise CalendarError(400, "status must be open, done or dismissed")
    if item["repeat"] != "none" and status == "done":
        raise CalendarError(400, "This activity repeats. Tick this occurrence, or dismiss it to end the series.")
    if status == "done":
        if item["status"] != "done":
            _close(item, actor)
        return
    if status == "open":
        _reopen(item)
        return
    item["status"] = "dismissed"
    item["doneAt"] = ""
    item["doneBy"] = ""


def update_item(
    table: Any, item_id: str, body: dict[str, Any], *, actor: str, today: date | None = None
) -> dict[str, Any]:
    reject_unknown(body, UPDATE_FIELDS)
    current = get_item(table, item_id)
    if current is None:
        raise CalendarError(404, "Activity not found")
    if "expectedDueDate" in body and str(body.get("expectedDueDate") or "") != current["dueDate"]:
        raise CalendarError(409, "This activity moved. Refresh and try again.")
    day = today or date.fromisoformat(today_hkt())
    if "occurrence" in body:
        extra = set(body) - OCCURRENCE_FIELDS
        if extra:
            raise CalendarError(400, "Tick, skip, or undo on its own.")
        _apply_occurrence(current, str(body.get("occurrence") or ""), actor, day)
        _touch(current, actor)
        _put(table, current)
        return _with_bucket(current, day)
    merged_body = {
        "title": current["title"],
        "detail": current["detail"],
        "dueDate": current["dueDate"],
        "dueTime": current["dueTime"],
        "dueKind": current["dueKind"],
        "startDate": current["startDate"],
        "repeat": current["repeat"],
        "repeatUntil": current["repeatUntil"],
        "category": current["category"],
        "persona": current["persona"],
        "minutes": current["minutes"],
        "source": current["source"],
        "note": current["note"],
    }
    for key in merged_body:
        if key in body:
            merged_body[key] = body[key]
    fields = checked_item(merged_body, item_id=item_id)
    if (
        fields["repeat"] == "monthly"
        and current["repeat"] == "monthly"
        and fields["dueDate"] == current["dueDate"]
        and int(current["repeatDay"] or 0)
    ):
        fields["repeatDay"] = int(current["repeatDay"])
    current.update(fields)
    if "status" in body:
        _apply_status(current, str(body.get("status") or ""), actor)
    _touch(current, actor)
    _put(table, current)
    return _with_bucket(current, day)


def append_board_note(table: Any, item_id: str, text: str, *, actor: str) -> dict[str, Any]:
    """Append a persona note. The founder's note stays as they left it."""
    current = get_item(table, item_id)
    if current is None:
        raise CalendarError(404, "Activity not found")
    note = checked_note(text, limit=MAX_BOARD_NOTE)
    if not note:
        raise CalendarError(400, "note must not be empty")
    current["boardNotes"] = [*current["boardNotes"], {"at": now_iso(), "by": actor, "text": note}][-MAX_BOARD_NOTES:]
    _touch(current, actor)
    _put(table, current)
    return _with_bucket(current, date.fromisoformat(today_hkt()))


def delete_item(table: Any, item_id: str) -> None:
    if get_item(table, item_id) is None:
        raise CalendarError(404, "Activity not found")
    table.delete_item(Key=_key(item_id))


def seed_state(table: Any) -> dict[str, Any]:
    doc = _get_state(table, _SEED_PK) or {}
    ids = doc.get("appliedIds") or []
    return {
        "version": int(doc.get("version") or 0),
        "appliedIds": [str(value) for value in ids],
        "appliedAt": str(doc.get("appliedAt") or ""),
        "appliedBy": str(doc.get("appliedBy") or ""),
    }


def save_seed_state(table: Any, doc: dict[str, Any]) -> None:
    _put_state(table, _SEED_PK, doc)


def _line(item: dict[str, Any], when: str) -> str:
    kind = "by" if item["dueKind"] == "by" else "on"
    return f"{when} {kind} {item['title']} [{item['category']}] id {item['itemId']}"


def digest_for_context(table: Any) -> dict[str, Any]:
    day = date.fromisoformat(today_hkt())
    items = [_with_bucket(item, day) for item in list_items(table)]
    grouped: dict[str, list[dict[str, Any]]] = {name: [] for name in _CONTEXT_CAPS}
    for item in sorted(items, key=_sort_key):
        bucket = item["bucket"]
        if bucket in ("overdue", "today", "underway", "week"):
            grouped[bucket].append(item)
    done_rows: list[tuple[str, str]] = []
    for item in items:
        if item["status"] == "done":
            done_rows.append((item["doneAt"] or item["updatedAt"], _line(item, item["dueDate"])))
        for row in item["history"]:
            if row.get("outcome") == "done":
                done_rows.append((str(row.get("at") or ""), _line(item, str(row.get("occurrence") or item["dueDate"]))))
    done_rows.sort(reverse=True)
    dismissed = [item for item in items if item["status"] == "dismissed"]
    dismissed.sort(key=lambda item: item["updatedAt"], reverse=True)
    lines = ["--- Founder's calendar ---", _count_line(counts_for(items, day))]
    labels = (
        ("overdue", "Overdue"),
        ("today", "Today"),
        ("underway", "Under way"),
        ("week", "Next 7 days"),
    )
    for key, label in labels:
        rows = grouped[key][: _CONTEXT_CAPS[key]]
        if not rows:
            continue
        lines.append(f"{label}:")
        lines.extend(f"- {_line(item, item['dueDate'])}" for item in rows)
    if done_rows:
        lines.append("Recently done:")
        lines.extend(f"- {text}" for _, text in done_rows[: _CONTEXT_CAPS["done"]])
    if dismissed:
        lines.append("Recently dismissed:")
        lines.extend(f"- {_line(item, item['dueDate'])}" for item in dismissed[: _CONTEXT_CAPS["dismissed"]])
    import board_founder
    import board_phase2
    import board_store

    lines.extend(board_founder.calendar_cut_lines(items, board_phase2.minutes_cap(board_store.load_settings(table))))
    text = "\n".join(lines)
    if len(text) > _CONTEXT_LIMIT:
        text = text[: _CONTEXT_LIMIT - 1].rstrip() + "…"
    return {"text": text, "counts": counts_for(items, day)}


def _count_line(counts: dict[str, int]) -> str:
    return (
        f"Open {counts['open']}, overdue {counts['overdue']}, today {counts['today']}, "
        f"under way {counts['underway']}, next 7 days {counts['week']}."
    )


def contact_message() -> str:
    return CONTACT_MESSAGE
