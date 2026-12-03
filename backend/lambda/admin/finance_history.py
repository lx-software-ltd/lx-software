"""Append-only versions for the eight House Finance sheets.

The sheet item stays the current view. A change adds version rows and never
edits an older one. A delete drops the row from the sheet and keeps the versions.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from botocore.exceptions import ClientError
from contract_constants import INCOME_RECORD_CATEGORIES
from ddb_convert import _from_ddb_nested, _to_ddb_nested
from finance_store import (
    _finance_sheet_ddb_key,
    _load_accounts_records,
    _load_allocation_stored_records,
    _load_finance_expenses_ledger_with_allocation,
    _load_finance_sheet,
    _load_investment_records,
    _load_liabilities_records,
    _load_pension_records,
    _load_savings_records,
)
from http_common import _log_event
from timeutil import format_iso_millis, utc_now

SHEETS = (
    "income",
    "expenses",
    "investments",
    "savings",
    "pension",
    "accounts",
    "liabilities",
    "allocations",
)
PERCENTS_ID = "__allocation-percents__"
CONFLICT_MESSAGE = "The sheet changed while it was being saved. Reload and try again."
_CHUNK = 99
_ATTEMPTS = 3
_ID_FIELD = {slug: "expenseId" if slug == "allocations" else "id" for slug in SHEETS}


class FinanceSheetConflict(RuntimeError):
    """Another save won the revision check."""


def save_finance_sheet(
    table: Any,
    slug: str,
    records: list[dict[str, Any]],
    *,
    extra: dict[str, Any] | None = None,
    actor: str,
    source: str,
    request_id: str = "",
) -> bool:
    """Write the sheet. Return False when a bank sync loses the revision race."""
    for _attempt in range(_ATTEMPTS):
        try:
            _save_once(table, slug, records, extra, actor, source, request_id)
            return True
        except FinanceSheetConflict:
            _log_event("warning", tag="finance_sheet_conflict", sheet=slug, source=source)
    if source == "bank-sync":
        return False
    raise FinanceSheetConflict(CONFLICT_MESSAGE)


def _save_once(
    table: Any,
    slug: str,
    records: list[dict[str, Any]],
    extra: dict[str, Any] | None,
    actor: str,
    source: str,
    request_id: str,
) -> None:
    id_field = _ID_FIELD[slug]
    doc = _sheet_doc(table, slug)
    rev = _rev_of(doc)
    stored = _tagged(_load_rows(table, slug), _stored_percents(doc), id_field)
    incoming = _tagged(list(records), _incoming_percents(extra), id_field)
    history = _all_versions(table, slug) if rev is None else []
    base = rev if rev is not None else 0
    layers: list[tuple[str, list[dict[str, Any]]]] = []
    if rev is None and history:
        base = max(int(row.get("revision") or 0) for row in history)
        replayed = _replay(history)
        gap = _diff(replayed, stored, id_field)
        if gap:
            layers.append(("resync", gap))
    changed = _diff(stored, incoming, id_field)
    if rev is None and not history and changed and stored:
        _write_baselines(table, slug, stored, id_field, actor, source, request_id)
    if changed:
        layers.append((source, changed))
    if not layers:
        _commit(table, [_state_op(slug, records, extra, rev, rev)])
        return
    rev_now = base
    expected = rev
    for index, (layer_source, events) in enumerate(layers):
        offset = 0
        while offset < len(events):
            chunk = events[offset : offset + _CHUNK]
            offset += len(chunk)
            rev_now += 1
            last = index == len(layers) - 1 and offset >= len(events)
            written_records = records if last else _untag(_apply(stored, chunk, id_field), id_field)[0]
            written_extra = extra if last else _untag(_apply(stored, chunk, id_field), id_field)[1]
            if not last:
                stored = _apply(stored, chunk, id_field)
            ops = [_state_op(slug, written_records, written_extra, rev_now, expected)]
            changed_at = format_iso_millis(utc_now())
            for event in chunk:
                ops.append(_version_op(slug, rev_now, event, actor, layer_source, request_id, changed_at))
            _commit(table, ops)
            expected = rev_now


def _load_rows(table: Any, slug: str) -> list[dict[str, Any]]:
    if slug == "income":
        return _load_finance_sheet(table, "income", INCOME_RECORD_CATEGORIES)
    if slug == "expenses":
        rows, _percents = _load_finance_expenses_ledger_with_allocation(table)
        return rows
    if slug == "investments":
        return _load_investment_records(table)
    if slug == "savings":
        return _load_savings_records(table)
    if slug == "pension":
        return _load_pension_records(table)
    if slug == "accounts":
        return _load_accounts_records(table)
    if slug == "liabilities":
        return _load_liabilities_records(table)
    return _load_allocation_stored_records(table)


def _sheet_doc(table: Any, slug: str) -> dict[str, Any] | None:
    item = table.get_item(Key=_finance_sheet_ddb_key(slug)).get("Item")
    if not item:
        return None
    payload = {key: value for key, value in item.items() if key not in ("pk", "sk")}
    nested = _from_ddb_nested(payload)
    return nested if isinstance(nested, dict) else {}


def _rev_of(doc: dict[str, Any] | None) -> int | None:
    raw = None if doc is None else doc.get("rev")
    if isinstance(raw, bool) or not isinstance(raw, int):
        return None
    return raw


def _stored_percents(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    if doc is None or "expenseIncomeAllocationPercents" not in doc:
        return None
    from finance_store import _sanitize_expense_income_allocation_percentages

    return _sanitize_expense_income_allocation_percentages(doc.get("expenseIncomeAllocationPercents"))


def _incoming_percents(extra: dict[str, Any] | None) -> dict[str, Any] | None:
    if not extra or "expenseIncomeAllocationPercents" not in extra:
        return None
    raw = extra.get("expenseIncomeAllocationPercents")
    return dict(raw) if isinstance(raw, dict) else None


def _tagged(rows: list[dict[str, Any]], percents: dict[str, Any] | None, id_field: str) -> list[dict[str, Any]]:
    del id_field
    tagged = [dict(row) for row in rows]
    if percents is not None:
        tagged.append({"id": PERCENTS_ID, **percents})
    return tagged


def _untag(rows: list[dict[str, Any]], id_field: str) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    records: list[dict[str, Any]] = []
    percents = None
    for row in rows:
        if row.get("id") == PERCENTS_ID or row.get(id_field) == PERCENTS_ID:
            percents = {key: value for key, value in row.items() if key != "id"}
            continue
        records.append(row)
    extra = {"expenseIncomeAllocationPercents": percents} if percents is not None else None
    return records, extra


def _row_id(row: dict[str, Any], id_field: str) -> str:
    if row.get("id") == PERCENTS_ID:
        return PERCENTS_ID
    return str(row.get(id_field) or "")


def _canon(value: Any) -> Any:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, Decimal):
        value = int(value) if value == int(value) else float(value)
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return int(value)
    if isinstance(value, int | float):
        return value
    if isinstance(value, dict):
        return {key: _canon(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_canon(item) for item in value]
    return value


def _body(row: dict[str, Any]) -> dict[str, Any]:
    return {key: _canon(value) for key, value in row.items() if key != "lastUpdated"}


def _diff(stored: list[dict[str, Any]], incoming: list[dict[str, Any]], id_field: str) -> list[dict[str, Any]]:
    old = {_row_id(row, id_field): row for row in stored if _row_id(row, id_field)}
    new = {_row_id(row, id_field): row for row in incoming if _row_id(row, id_field)}
    events: list[dict[str, Any]] = []
    for record_id in sorted(set(old) | set(new)):
        previous = old.get(record_id)
        row = new.get(record_id)
        if previous is None and row is not None:
            events.append({"action": "created", "recordId": record_id, "record": dict(row)})
        elif row is None and previous is not None:
            events.append({"action": "deleted", "recordId": record_id, "previous": dict(previous)})
        elif previous is not None and row is not None and _body(previous) != _body(row):
            events.append({"action": "updated", "recordId": record_id, "record": dict(row), "previous": dict(previous)})
    return events


def _apply(rows: list[dict[str, Any]], events: list[dict[str, Any]], id_field: str) -> list[dict[str, Any]]:
    by_id = {_row_id(row, id_field): dict(row) for row in rows}
    order = [_row_id(row, id_field) for row in rows]
    for event in events:
        record_id = str(event["recordId"])
        if event["action"] == "deleted":
            by_id.pop(record_id, None)
            order = [item for item in order if item != record_id]
            continue
        by_id[record_id] = dict(event["record"])
        if record_id not in order:
            order.append(record_id)
    return [by_id[item] for item in order if item in by_id]


def _replay(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    state: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    ordered = sorted(rows, key=lambda row: (int(row.get("revision") or 0), str(row.get("sk") or "")))
    for row in ordered:
        record_id = str(row.get("recordId") or "")
        if not record_id:
            continue
        if row.get("action") == "deleted":
            state.pop(record_id, None)
            continue
        record = row.get("record")
        if isinstance(record, dict):
            state[record_id] = dict(record)
            if record_id not in order:
                order.append(record_id)
    return [state[record_id] for record_id in order if record_id in state]


def _write_baselines(
    table: Any,
    slug: str,
    stored: list[dict[str, Any]],
    id_field: str,
    actor: str,
    source: str,
    request_id: str,
) -> None:
    changed_at = format_iso_millis(utc_now())
    for row in stored:
        event = {"action": "baseline", "recordId": _row_id(row, id_field), "record": dict(row)}
        item = _version_item(slug, 0, event, actor, source, request_id, changed_at)
        try:
            table.put_item(Item=item, ConditionExpression="attribute_not_exists(pk)")
        except ClientError as exc:
            if _error_code(exc) != "ConditionalCheckFailedException":
                raise


def _state_op(
    slug: str,
    records: list[dict[str, Any]],
    extra: dict[str, Any] | None,
    rev: int | None,
    expected: int | None,
) -> dict[str, Any]:
    doc: dict[str, Any] = {"records": records}
    if extra:
        doc.update(extra)
    if rev is not None:
        doc["rev"] = rev
    item = {**_finance_sheet_ddb_key(slug), **_to_ddb_nested(doc)}
    if expected is None:
        return {"item": item, "condition": "attribute_not_exists(rev)", "values": {}}
    return {"item": item, "condition": "rev = :rev", "values": {":rev": expected}}


def _version_op(
    slug: str,
    revision: int,
    event: dict[str, Any],
    actor: str,
    source: str,
    request_id: str,
    changed_at: str,
) -> dict[str, Any]:
    return {
        "item": _version_item(slug, revision, event, actor, source, request_id, changed_at),
        "condition": "attribute_not_exists(pk)",
        "values": {},
    }


def _version_item(
    slug: str,
    revision: int,
    event: dict[str, Any],
    actor: str,
    source: str,
    request_id: str,
    changed_at: str,
) -> dict[str, Any]:
    record_id = str(event["recordId"])
    item: dict[str, Any] = {
        "pk": f"FINHIST#{slug}",
        "sk": f"{revision:010d}#{record_id}",
        "gsi1pk": f"FINHIST#{slug}#{record_id}",
        "gsi1sk": f"{revision:010d}",
        "sheet": slug,
        "recordId": record_id,
        "revision": revision,
        "action": event["action"],
        "changedAt": changed_at,
        "actor": actor,
        "source": source,
    }
    if request_id:
        item["requestId"] = request_id
    if event.get("record") is not None:
        item["record"] = event["record"]
    if event.get("previous") is not None:
        item["previous"] = event["previous"]
    nested = _to_ddb_nested(item)
    return nested if isinstance(nested, dict) else item


def _commit(table: Any, ops: list[dict[str, Any]]) -> None:
    writer = getattr(table, "transact_write", None)
    if callable(writer):
        try:
            writer(ops)
        except ClientError as exc:
            if _error_code(exc) in ("TransactionCanceledException", "ConditionalCheckFailedException"):
                raise FinanceSheetConflict(CONFLICT_MESSAGE) from exc
            raise
        return
    _commit_dynamo(table, ops)


def _commit_dynamo(table: Any, ops: list[dict[str, Any]]) -> None:
    from boto3.dynamodb.types import TypeSerializer
    from config import records_table_name

    serializer = TypeSerializer()
    transact = []
    for op in ops:
        put: dict[str, Any] = {
            "TableName": records_table_name(),
            "Item": {key: serializer.serialize(value) for key, value in op["item"].items()},
            "ConditionExpression": op["condition"],
        }
        if op.get("values"):
            put["ExpressionAttributeValues"] = {key: serializer.serialize(value) for key, value in op["values"].items()}
        transact.append({"Put": put})
    try:
        table.meta.client.transact_write_items(TransactItems=transact)
    except ClientError as exc:
        if _error_code(exc) in ("TransactionCanceledException", "ConditionalCheckFailedException"):
            raise FinanceSheetConflict(CONFLICT_MESSAGE) from exc
        raise


def _all_versions(table: Any, slug: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    start = None
    while True:
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": "pk = :pk",
            "ExpressionAttributeValues": {":pk": f"FINHIST#{slug}"},
        }
        if start is not None:
            kwargs["ExclusiveStartKey"] = start
        result = table.query(**kwargs)
        for item in result.get("Items") or []:
            nested = _from_ddb_nested(item)
            if isinstance(nested, dict):
                rows.append(nested)
        start = result.get("LastEvaluatedKey")
        if not start:
            return rows


def _error_code(exc: ClientError) -> str:
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return ""
    error = response.get("Error")
    if not isinstance(error, dict):
        return ""
    return str(error.get("Code") or "")
