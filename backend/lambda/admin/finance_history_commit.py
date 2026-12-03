"""DynamoDB transactions for a House Finance sheet save."""

from __future__ import annotations

from typing import Any

from botocore.exceptions import ClientError

CONFLICT_MESSAGE = "The sheet changed while it was being saved. Reload and try again."
PARTIAL_MESSAGE = "Part of this save was stored before the sheet changed again. Reload and try again."
_CONFLICT_CODES = frozenset({"ConditionalCheckFailed", "TransactionConflict"})


class FinanceSheetConflict(RuntimeError):
    """A sheet write lost its revision check, or the transaction was cancelled for it."""

    def __init__(self, message: str, *, transient: bool = False, partial: bool = False) -> None:
        super().__init__(message)
        self.transient = transient
        self.partial = partial


def _commit(table: Any, ops: list[dict[str, Any]]) -> None:
    writer = getattr(table, "transact_write", None)
    if callable(writer):
        try:
            writer(ops)
        except ClientError as exc:
            _raise_if_conflict(exc)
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
        _raise_if_conflict(exc)
        raise


def _raise_if_conflict(exc: ClientError) -> None:
    """Map a lost condition or a transient item conflict. Leave every other error alone."""
    code = _error_code(exc)
    if code == "ConditionalCheckFailedException":
        raise FinanceSheetConflict(CONFLICT_MESSAGE) from exc
    if code != "TransactionCanceledException":
        return
    reasons = [item for item in _cancellation_codes(exc) if item and item != "None"]
    if not reasons or any(item not in _CONFLICT_CODES for item in reasons):
        return
    transient = "ConditionalCheckFailed" not in reasons
    raise FinanceSheetConflict(CONFLICT_MESSAGE, transient=transient) from exc


def _cancellation_codes(exc: ClientError) -> list[str]:
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return []
    reasons = response.get("CancellationReasons")
    if isinstance(reasons, list):
        found = [str(item.get("Code") or "") for item in reasons if isinstance(item, dict)]
        if found:
            return found
    error = response.get("Error")
    message = str(error.get("Message") or "") if isinstance(error, dict) else ""
    start = message.rfind("[")
    end = message.rfind("]")
    if start < 0 or end <= start:
        return []
    return [part.strip() for part in message[start + 1 : end].split(",") if part.strip()]


def _error_code(exc: ClientError) -> str:
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return ""
    error = response.get("Error")
    if not isinstance(error, dict):
        return ""
    return str(error.get("Code") or "")
