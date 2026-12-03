"""Move one expenditure line between editable statement books."""

from __future__ import annotations

import json
from typing import Any

import board_store
from botocore.exceptions import ClientError
from config import records_table_name
from contract_constants import (
    FINANCE_STATEMENT_BOOK_KEYS,
    MIRRORED_STATEMENT_BOOK_KEYS,
    STATEMENT_BOOK_LABELS,
)
from ddb_convert import _to_ddb_nested
from finance_store import (
    _MIRROR_ITEM_SOFT_LIMIT,
    _finance_owner_ddb_key,
    _load_finance_owner,
    _normalize_finance_payload,
)
from http_common import _audit, _json_response, _parse_json_body

MOVABLE_BOOKS = frozenset(FINANCE_STATEMENT_BOOK_KEYS - MIRRORED_STATEMENT_BOOK_KEYS)
_NO_REVISION = "attribute_not_exists(rev)"


class MoveExpenseError(Exception):
    """A move the caller can correct. ``status`` is the HTTP status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _mirrored_message(book: str) -> str:
    label = STATEMENT_BOOK_LABELS.get(book, book)
    return f"{label} records come from the product database and cannot be edited here."


def _editable_names() -> str:
    labels = [STATEMENT_BOOK_LABELS.get(key, key) for key in sorted(MOVABLE_BOOKS)]
    if len(labels) < 2:
        return ", ".join(labels)
    return ", ".join(labels[:-1]) + f", or {labels[-1]}"


def move_statement_expense(table: Any, source: Any, dest: Any, line_id: Any) -> dict[str, Any]:
    """Take one expenditure line off ``source`` and append it to ``dest``.

    Both book items are written in one transaction. The line keeps its id,
    amounts, currency, and attachments.
    """
    if source in MIRRORED_STATEMENT_BOOK_KEYS or dest in MIRRORED_STATEMENT_BOOK_KEYS:
        mirrored = source if source in MIRRORED_STATEMENT_BOOK_KEYS else dest
        raise MoveExpenseError(403, _mirrored_message(str(mirrored)))
    if source not in MOVABLE_BOOKS or dest not in MOVABLE_BOOKS:
        raise MoveExpenseError(400, f"from and to must be {_editable_names()}")
    if source == dest:
        raise MoveExpenseError(400, "Choose a different book")
    if not isinstance(line_id, str) or not line_id.strip():
        raise MoveExpenseError(400, "lineId is required")
    line_id = line_id.strip()

    source_data = _load_finance_owner(table, source)
    dest_data = _load_finance_owner(table, dest)
    source_lines = [ln for ln in (source_data.get("lines") or []) if isinstance(ln, dict)]
    dest_lines = [ln for ln in (dest_data.get("lines") or []) if isinstance(ln, dict)]
    matches = [ln for ln in source_lines if str(ln.get("id") or "") == line_id]
    if not matches:
        raise MoveExpenseError(404, "Expense not found")
    line = matches[0]
    if line.get("type") != "expenditure":
        raise MoveExpenseError(400, "Only an expense can be moved")
    if any(str(ln.get("id") or "") == line_id for ln in dest_lines):
        raise MoveExpenseError(409, "That expense is already on the destination book")

    kept = [ln for ln in source_lines if str(ln.get("id") or "") != line_id]
    source_payload = _book_payload(source_data, kept)
    dest_payload = _book_payload(dest_data, [*dest_lines, line])
    stored = next(ln for ln in dest_payload["lines"] if ln["id"] == line_id)
    _commit(table, [_item(source, source_payload), _item(dest, dest_payload)])
    return {"from": source, "to": dest, "line": stored}


def _book_payload(data: dict[str, Any], lines: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        payload = _normalize_finance_payload(
            {
                "defaultCurrency": data.get("defaultCurrency") or "HKD",
                "float": data.get("float") or {"amount": 0, "currency": "HKD"},
                "lines": lines,
            }
        )
    except ValueError as exc:
        raise MoveExpenseError(400, str(exc)) from exc
    return payload


def _item(book: str, payload: dict[str, Any]) -> dict[str, Any]:
    item = {**_finance_owner_ddb_key(book), **_to_ddb_nested(payload)}
    encoded = json.dumps(item, default=str).encode("utf-8")
    if len(encoded) > _MIRROR_ITEM_SOFT_LIMIT:
        label = STATEMENT_BOOK_LABELS.get(book, book)
        raise MoveExpenseError(400, f"The {label} statement book is too large to store.")
    return item


def _commit(table: Any, items: list[dict[str, Any]]) -> None:
    ops = [{"item": item, "condition": _NO_REVISION} for item in items]
    writer = getattr(table, "transact_write", None)
    try:
        if callable(writer):
            writer(ops)
            return
        transact = [
            {
                "Put": {
                    "TableName": records_table_name(),
                    "Item": op["item"],
                    "ConditionExpression": op["condition"],
                }
            }
            for op in ops
        ]
        table.meta.client.transact_write_items(TransactItems=transact)
    except ClientError as exc:
        if _is_conflict(exc):
            raise MoveExpenseError(
                409,
                "The book changed while the expense was being moved. Reload and try again.",
            ) from exc
        raise


def _is_conflict(exc: ClientError) -> bool:
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return False
    error = response.get("Error")
    code = str(error.get("Code") or "") if isinstance(error, dict) else ""
    if code == "ConditionalCheckFailedException":
        return True
    if code != "TransactionCanceledException":
        return False
    reasons = response.get("CancellationReasons")
    if not isinstance(reasons, list):
        return True
    codes = [
        str(item.get("Code") or "")
        for item in reasons
        if isinstance(item, dict) and str(item.get("Code") or "") not in ("", "None")
    ]
    if not codes:
        return True
    return all(item in ("ConditionalCheckFailed", "TransactionConflict") for item in codes)


def move_expense_http(event, method, path, user_sub, _admin_claims):
    if method != "POST" or path != "/finance/move-expense":
        return None
    body = _parse_json_body(event)
    if not isinstance(body, dict):
        body = {}
    try:
        result = move_statement_expense(
            board_store.records_table(),
            body.get("from"),
            body.get("to"),
            body.get("lineId"),
        )
    except MoveExpenseError as exc:
        return _json_response(exc.status, {"message": str(exc)})
    _audit(user_sub, "FINANCE_MOVE_EXPENSE", f"{result['from']}->{result['to']}", event)
    return _json_response(200, result)
