"""Append-only versions for the eight House Finance sheets.

The sheet item stays the current view. A change adds version rows and never
edits an older one. A delete drops the row from the sheet and keeps the versions.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from botocore.exceptions import ClientError
from contract_constants import INCOME_RECORD_CATEGORIES
from ddb_convert import _from_ddb_nested, _to_ddb_nested
from finance_history_commit import CONFLICT_MESSAGE, PARTIAL_MESSAGE, FinanceSheetConflict, _commit, _error_code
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
    _merge_accounts_last_updated,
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
_CHUNK = 99
_ATTEMPTS = 3
_ID_FIELD = {slug: "expenseId" if slug == "allocations" else "id" for slug in SHEETS}
_RECORD_LABEL = {
    "income": "incomeRecords",
    "expenses": "expenseRecords",
    "investments": "investmentRecords",
    "savings": "savingsRecords",
    "pension": "pensionRecords",
    "accounts": "accountRecords",
    "liabilities": "liabilityRecords",
    "allocations": "allocationRecords",
}
Rebuild = Callable[[list[dict[str, Any]]], list[dict[str, Any]]]


def save_finance_sheet(
    table: Any,
    slug: str,
    records: list[dict[str, Any]],
    *,
    extra: dict[str, Any] | None = None,
    actor: str,
    source: str,
    request_id: str = "",
    rebuild: Rebuild | None = None,
) -> bool:
    """Write the sheet.

    A lost revision check is not retried: the caller's list would overwrite the
    newer sheet. A transient transaction conflict is retried. ``rebuild`` is
    called with the rows just loaded, and those retries use its result. Bank
    sync uses that so a concurrent edit of another field survives. Return False
    when a bank sync still cannot land. A partial chunk raises even for bank sync.
    """
    failure: FinanceSheetConflict | None = None
    for attempt in range(_ATTEMPTS):
        try:
            _save_once(table, slug, records, extra, actor, source, request_id, rebuild)
            return True
        except FinanceSheetConflict as exc:
            failure = exc
            _log_event(
                "warning",
                tag="finance_sheet_conflict",
                sheet=slug,
                source=source,
                transient=exc.transient,
                partial=exc.partial,
            )
            can_retry = (exc.transient or rebuild is not None) and not exc.partial
            if not can_retry or attempt + 1 == _ATTEMPTS:
                break
    if failure is not None and source == "bank-sync" and not failure.partial:
        return False
    if failure is not None:
        raise failure
    raise FinanceSheetConflict(CONFLICT_MESSAGE)


def _save_once(
    table: Any,
    slug: str,
    records: list[dict[str, Any]],
    extra: dict[str, Any] | None,
    actor: str,
    source: str,
    request_id: str,
    rebuild: Rebuild | None,
) -> None:
    id_field = _ID_FIELD[slug]
    doc = _sheet_doc(table, slug)
    rev = _rev_of(doc)
    loaded = _load_rows(table, slug)
    if rebuild is not None:
        records = rebuild(loaded)
    duplicate = _duplicate_record_id(slug, records, id_field)
    if duplicate:
        raise ValueError(duplicate)
    stored = _tagged(loaded, _stored_percents(doc), id_field)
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
    progressed = False
    if rev is None and not history and changed and stored:
        progressed = _write_baselines(table, slug, stored, id_field, actor, source, request_id)
    if changed:
        layers.append((source, changed))
    if not layers:
        stamp = base if rev is None and history else rev
        _commit(table, [_state_op(slug, records, extra, stamp, rev)])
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
            if last:
                written_records, written_extra = records, extra
            else:
                applied = _apply(stored, chunk, id_field)
                written_records, written_extra = _untag(applied, id_field)
                stored = applied
            ops = [_state_op(slug, written_records, written_extra, rev_now, expected)]
            changed_at = format_iso_millis(utc_now())
            for event in chunk:
                ops.append(_version_op(slug, rev_now, event, actor, layer_source, request_id, changed_at))
            try:
                _commit(table, ops)
            except FinanceSheetConflict as exc:
                if progressed:
                    raise FinanceSheetConflict(PARTIAL_MESSAGE, transient=exc.transient, partial=True) from exc
                raise
            progressed = True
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


def _sheet_doc(table: Any, slug: str, *, consistent: bool = False) -> dict[str, Any] | None:
    kwargs: dict[str, Any] = {"Key": _finance_sheet_ddb_key(slug)}
    if consistent:
        kwargs["ConsistentRead"] = True
    item = table.get_item(**kwargs).get("Item")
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
) -> bool:
    changed_at = format_iso_millis(utc_now())
    wrote = False
    for row in stored:
        event = {"action": "baseline", "recordId": _row_id(row, id_field), "record": dict(row)}
        item = _version_item(slug, 0, event, actor, source, request_id, changed_at)
        try:
            table.put_item(Item=item, ConditionExpression="attribute_not_exists(pk)")
            wrote = True
        except ClientError as exc:
            if _error_code(exc) != "ConditionalCheckFailedException":
                raise
    return wrote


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


def _duplicate_record_id(slug: str, records: list[dict[str, Any]], id_field: str) -> str | None:
    seen: set[str] = set()
    label = _RECORD_LABEL[slug]
    for index, row in enumerate(records):
        if not isinstance(row, dict):
            continue
        raw = row.get(id_field)
        if not isinstance(raw, str) or not raw.strip():
            continue
        record_id = raw.strip()
        if record_id in seen:
            return f"{label}[{index}].{id_field} is duplicated"
        seen.add(record_id)
    return None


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


def store_synced_balances(table: Any, updated_values: dict[str, float], results: list[dict[str, Any]]) -> None:
    """Apply bank balances onto the accounts sheet as it stands now.

    A lost race retries from a fresh read, so an edit to another field is kept.
    When the save still fails, the accounts this sync tried to update are errors.
    """
    seen: set[str] = set(updated_values)

    def rebuild(stored: list[dict[str, Any]]) -> list[dict[str, Any]]:
        merged_rows: list[dict[str, Any]] = []
        seen.clear()
        for record in stored:
            updated = dict(record)
            record_id = record.get("id")
            if isinstance(record_id, str) and record_id in updated_values:
                updated["recordedValue"] = updated_values[record_id]
                seen.add(record_id)
            updated.pop("lastUpdated", None)
            merged_rows.append(updated)
        return _merge_accounts_last_updated(merged_rows, stored)

    message = "accounts sheet changed during sync"
    try:
        saved = save_finance_sheet(
            table,
            "accounts",
            [],
            actor="system:bank-sync",
            source="bank-sync",
            rebuild=rebuild,
        )
    except FinanceSheetConflict as exc:
        saved = False
        message = str(exc)
    except ValueError as exc:
        saved = False
        message = str(exc)
    if saved:
        for result in results:
            record_id = result.get("accountRecordId")
            if result.get("status") == "ok" and record_id in updated_values and record_id not in seen:
                result["status"] = "error"
                result["message"] = "Accounts-sheet record not found"
        return
    for result in results:
        if result.get("status") == "ok" and result.get("accountRecordId") in updated_values:
            result["status"] = "error"
            result["message"] = message
