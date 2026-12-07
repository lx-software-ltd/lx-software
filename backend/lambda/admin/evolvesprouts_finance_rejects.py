"""Rows the Evolve Sprouts mirror refuses because a field is missing.

The summary count stays in ``evolvesprouts_finance``. This module names the
rows behind that count and caps the list stored on the mirror snapshot.
"""

from __future__ import annotations

from typing import Any

ROW_LIMIT = 200
_KINDS = ("invoice", "refund", "expense")
_FIELDS = ("amount", "currency", "date")


def invoice_description(row: dict[str, Any]) -> str:
    number = " ".join(str(row.get("invoice_number") or "").split())
    bill_to = " ".join(str(row.get("bill_to_display_name") or "").split())
    parts = [part for part in (number, bill_to) if part]
    detail = " ".join(parts) if parts else str(row.get("id") or "")
    return detail[:8000]


def expense_description(row: dict[str, Any]) -> str:
    vendor = " ".join(str(row.get("vendor_name") or "").split())
    number = " ".join(str(row.get("invoice_number") or "").split())
    parts = [part for part in (vendor, number) if part]
    detail = " ".join(parts) if parts else str(row.get("id") or "")
    return detail[:8000]


def classify_incomplete(
    rejects: list[dict[str, Any]],
    kind: str,
    row_id: str,
    label: str,
    amounts_ok: bool,
    currency_present: bool,
    day_ok: bool,
    balance_due_open: bool = False,
) -> int | None:
    """``None`` when the row can become a book line.

    ``0`` when the row has no id and is ignored. ``1`` when it is incomplete:
    the row is appended until ``ROW_LIMIT``, and the caller adds that 1 to
    ``skippedIncomplete`` even after the list is full.
    """
    if kind not in _KINDS or not str(row_id or "").strip():
        return 0
    missing = [
        field
        for field, ok in (
            ("amount", amounts_ok),
            ("currency", currency_present),
            ("date", day_ok),
        )
        if not ok
    ]
    if not missing:
        return None
    if len(rejects) < ROW_LIMIT:
        item: dict[str, Any] = {
            "kind": kind,
            "id": str(row_id).strip(),
            "label": " ".join(str(label or "").split())[:500],
            "missing": missing,
        }
        if balance_due_open and not currency_present:
            item["countedTwice"] = True
        rejects.append(item)
    return 1


def stored_rejects(value: Any) -> list[dict[str, Any]]:
    """Drop a corrupt snapshot list rather than failing the summary read."""
    if not isinstance(value, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "")
        row_id = str(item.get("id") or "").strip()
        raw_missing = item.get("missing")
        if kind not in _KINDS or not row_id or not isinstance(raw_missing, list):
            continue
        missing = [field for field in raw_missing if field in _FIELDS]
        if not missing:
            continue
        row: dict[str, Any] = {
            "kind": kind,
            "id": row_id,
            "label": " ".join(str(item.get("label") or "").split())[:500],
            "missing": missing,
        }
        if item.get("countedTwice") is True:
            row["countedTwice"] = True
        rows.append(row)
        if len(rows) >= ROW_LIMIT:
            break
    return rows
