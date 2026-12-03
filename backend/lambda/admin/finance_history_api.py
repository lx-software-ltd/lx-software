"""Read API for House Finance sheet versions."""

from __future__ import annotations

from typing import Any

from ddb_convert import _from_ddb_nested
from finance_history import SHEETS, _canon, _rev_of, _sheet_doc
from http_common import _decode_cursor, _encode_cursor, _json_response
from timeutil import format_iso_millis, parse_iso_strict


def finance_history_http(
    event: dict[str, Any], method: str, path: str, user_sub: str | None, admin_claims: Any
) -> dict[str, Any]:
    del method, path, user_sub, admin_claims
    return finance_history_get_response(event)


def finance_history_get_response(event: dict[str, Any]) -> dict[str, Any]:
    """One sheet's versions. Query names arrive camelCase from the wire codec."""
    from board_store import records_table

    qs = event.get("queryStringParameters") or {}
    sheet = _text(qs.get("sheet"))
    if sheet not in SHEETS:
        allowed = ", ".join(SHEETS)
        return _json_response(400, {"message": f"sheet must be one of: {allowed}"})
    parsed = _read_query(qs)
    if isinstance(parsed, str):
        return _json_response(400, {"message": parsed})
    cursor_error = _cursor_error(sheet, parsed)
    if cursor_error:
        return _json_response(400, {"message": cursor_error})
    table = records_table()
    items, cursor = _collect(table, sheet, parsed)
    rev = _rev_of(_sheet_doc(table, sheet, consistent=True))
    body: dict[str, Any] = {
        "sheet": sheet,
        "revision": 0 if rev is None else rev,
        "items": [_public_version(item) for item in items],
    }
    if cursor is not None:
        body["nextCursor"] = _encode_cursor(cursor)
    return _json_response(200, body)


def _text(raw: Any) -> str:
    return raw.strip() if isinstance(raw, str) else ""


def _read_query(qs: dict[str, Any]) -> dict[str, Any] | str:
    limit_raw = _text(qs.get("limit"))
    limit = 100
    if limit_raw:
        try:
            limit = int(limit_raw)
        except ValueError:
            return "limit must be an integer from 1 to 200"
        if limit < 1 or limit > 200:
            return "limit must be an integer from 1 to 200"
    after_raw = _text(qs.get("afterRevision"))
    after = None
    if after_raw:
        try:
            after = int(after_raw)
        except ValueError:
            return "afterRevision must be an integer"
        if after < 0:
            return "afterRevision must be an integer"
    order = _text(qs.get("order")) or "asc"
    if order not in ("asc", "desc"):
        return "order must be asc or desc"
    try:
        since = format_iso_millis(parse_iso_strict(_text(qs.get("since")))) if _text(qs.get("since")) else ""
        until = format_iso_millis(parse_iso_strict(_text(qs.get("until")))) if _text(qs.get("until")) else ""
    except ValueError:
        return "since and until must be ISO-8601 timestamps"
    if since and until and since > until:
        return "since must be before until"
    cursor = None
    raw_cursor = _text(qs.get("cursor"))
    if raw_cursor:
        cursor = _decode_cursor(raw_cursor)
        if not isinstance(cursor, dict) or "pk" not in cursor or "sk" not in cursor:
            return "cursor is not valid"
    return {
        "record_id": _text(qs.get("recordId")),
        "after": after,
        "order": order,
        "limit": limit,
        "since": since,
        "until": until,
        "cursor": cursor,
    }


def _cursor_error(sheet: str, query: dict[str, Any]) -> str | None:
    cursor = query["cursor"]
    if cursor is None:
        return None
    pk = cursor.get("pk")
    sk = cursor.get("sk")
    if not isinstance(pk, str) or not isinstance(sk, str) or not sk or pk != f"FINHIST#{sheet}":
        return "cursor is not valid"
    if not query["record_id"]:
        return None
    expected = f"FINHIST#{sheet}#{query['record_id']}"
    gsi_sk = cursor.get("gsi1sk")
    if cursor.get("gsi1pk") != expected or not isinstance(gsi_sk, str) or not gsi_sk:
        return "cursor is not valid"
    return None


def _start_key(cursor: dict[str, Any], by_record: bool) -> dict[str, str]:
    key = {"pk": str(cursor["pk"]), "sk": str(cursor["sk"])}
    if by_record:
        key["gsi1pk"] = str(cursor["gsi1pk"])
        key["gsi1sk"] = str(cursor["gsi1sk"])
    return key


def _collect(table: Any, sheet: str, query: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    record_id = str(query["record_id"])
    by_record = bool(record_id)
    pk_name, sk_name = ("gsi1pk", "gsi1sk") if by_record else ("pk", "sk")
    values: dict[str, Any] = {":pk": f"FINHIST#{sheet}#{record_id}" if by_record else f"FINHIST#{sheet}"}
    expression = f"{pk_name} = :pk"
    after = query["after"]
    if after is not None:
        values[":sk"] = f"{after:010d}" if by_record else f"{after:010d}#\uffff"
        expression += f" AND {sk_name} > :sk"
    want = int(query["limit"])
    start = _start_key(query["cursor"], by_record) if isinstance(query["cursor"], dict) else None
    found: list[dict[str, Any]] = []
    last_kept: dict[str, Any] | None = None
    for _page in range(50):
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": expression,
            "ExpressionAttributeValues": values,
            "ScanIndexForward": query["order"] == "asc",
            "Limit": want - len(found) + 1,
        }
        if by_record:
            kwargs["IndexName"] = "gsi1"
        else:
            kwargs["ConsistentRead"] = True
        if start is not None:
            kwargs["ExclusiveStartKey"] = start
        result = table.query(**kwargs)
        batch = result.get("Items") or []
        last = result.get("LastEvaluatedKey")
        for item in batch:
            nested = _from_ddb_nested(item)
            if not isinstance(nested, dict) or not _in_window(nested, str(query["since"]), str(query["until"])):
                continue
            if len(found) == want:
                return found, _position(last_kept) if last_kept is not None else None
            found.append(nested)
            last_kept = item
        if not last:
            return found, None
        start = last
    return found, start if isinstance(start, dict) else None


def _in_window(item: dict[str, Any], since: str, until: str) -> bool:
    changed = str(item.get("changedAt") or "")
    if since and changed < since:
        return False
    if until and changed > until:
        return False
    return True


def _position(item: dict[str, Any]) -> dict[str, Any]:
    key = {"pk": item.get("pk"), "sk": item.get("sk")}
    if item.get("gsi1pk"):
        key["gsi1pk"] = item.get("gsi1pk")
        key["gsi1sk"] = item.get("gsi1sk")
    return key


def _public_version(item: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "sheet": item.get("sheet"),
        "recordId": item.get("recordId"),
        "revision": item.get("revision"),
        "action": item.get("action"),
        "changedAt": item.get("changedAt"),
        "actor": item.get("actor"),
        "source": item.get("source"),
    }
    if item.get("requestId"):
        out["requestId"] = item["requestId"]
    if isinstance(item.get("record"), dict):
        out["record"] = item["record"]
    if isinstance(item.get("previous"), dict):
        out["previous"] = item["previous"]
    if item.get("action") == "updated":
        changes = _changes(item.get("record"), item.get("previous"))
        if changes:
            out["changes"] = changes
    return out


def _changes(record: Any, previous: Any) -> dict[str, Any]:
    if not isinstance(record, dict) or not isinstance(previous, dict):
        return {}
    out: dict[str, Any] = {}
    for key in sorted(set(record) | set(previous)):
        if _canon(previous.get(key)) != _canon(record.get(key)):
            out[key] = {"from": previous.get(key), "to": record.get(key)}
    return out
