"""House Finance sheet writes. Each save keeps the previous version."""

from __future__ import annotations

from typing import Any

import board_store
from contract_constants import EXPENSE_RECORD_CATEGORIES, INCOME_RECORD_CATEGORIES
from finance_history import FinanceSheetConflict, save_finance_sheet
from finance_store import (
    _allocated_expense_ids_for_allocations,
    _build_allocation_records_for_response,
    _load_accounts_records,
    _load_allocation_stored_records,
    _load_existing_expense_income_allocation_percentages,
    _load_finance_expenses_ledger_with_allocation,
    _load_finance_sheet,
    _load_investment_records,
    _load_liabilities_records,
    _load_pension_records,
    _merge_accounts_last_updated,
    _merge_allocation_stored_last_updated,
    _merge_investment_last_updated,
    _merge_liabilities_last_updated,
    _merge_pension_last_updated,
    _normalize_accounts_sheet_payload,
    _normalize_allocations_sheet_payload,
    _normalize_investment_sheet_payload,
    _normalize_ledger_sheet_payload,
    _normalize_liabilities_sheet_payload,
    _normalize_pension_sheet_payload,
    _normalize_savings_sheet_payload,
    _sanitize_expense_income_allocation_percentages,
)
from http_common import _audit, _json_response, _parse_json_body, _request_id


def _save(
    table: Any,
    slug: str,
    records: list[dict[str, Any]],
    event: dict[str, Any],
    user_sub: str | None,
    extra: dict[str, Any] | None,
) -> dict[str, Any] | None:
    actor = f"user:{user_sub}" if user_sub else "user:unknown"
    try:
        save_finance_sheet(
            table,
            slug,
            records,
            extra=extra,
            actor=actor,
            source="admin-api",
            request_id=_request_id(event),
        )
    except FinanceSheetConflict as exc:
        return _json_response(409, {"message": str(exc)})
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    return None


def _http_finance_ledger_put(event, method, path, user_sub, admin_claims):
    del method, admin_claims
    sheet_routes: dict[str, tuple[str, frozenset[str], str]] = {
        "/finance/income": ("income", INCOME_RECORD_CATEGORIES, "incomeRecords"),
        "/finance/expenses": ("expenses", EXPENSE_RECORD_CATEGORIES, "expenseRecords"),
    }
    sheet_slug, cats, body_key = sheet_routes[path]
    body = _parse_json_body(event)
    try:
        normalized = _normalize_ledger_sheet_payload(body, body_key=body_key, categories=cats)
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    table = board_store.records_table()
    patched_perc = None
    if sheet_slug == "expenses":
        existing_perc = _load_existing_expense_income_allocation_percentages(table)
        if isinstance(body.get("expenseIncomeAllocationPercents"), dict):
            patched_perc = _sanitize_expense_income_allocation_percentages(body["expenseIncomeAllocationPercents"])
        else:
            patched_perc = existing_perc
        extra: dict[str, Any] | None = {"expenseIncomeAllocationPercents": patched_perc}
    else:
        extra = None
    failed = _save(table, sheet_slug, normalized, event, user_sub, extra)
    if failed is not None:
        return failed
    _audit(user_sub, "FINANCE_PUT", sheet_slug, event)
    if sheet_slug == "expenses":
        return _json_response(200, {body_key: normalized, "expenseIncomeAllocationPercents": patched_perc})
    return _json_response(200, {body_key: normalized})


def _http_finance_investments_put(event, method, path, user_sub, admin_claims):
    del method, path, admin_claims
    body = _parse_json_body(event)
    try:
        normalized = _normalize_investment_sheet_payload(body)
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    table = board_store.records_table()
    existing = _load_investment_records(table)
    merged = _merge_investment_last_updated(normalized, existing)
    failed = _save(table, "investments", merged, event, user_sub, None)
    if failed is not None:
        return failed
    _audit(user_sub, "FINANCE_PUT", "investments", event)
    return _json_response(200, {"investmentRecords": merged})


def _http_finance_savings_put(event, method, path, user_sub, admin_claims):
    del method, path, admin_claims
    body = _parse_json_body(event)
    try:
        normalized = _normalize_savings_sheet_payload(body)
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    table = board_store.records_table()
    failed = _save(table, "savings", normalized, event, user_sub, None)
    if failed is not None:
        return failed
    _audit(user_sub, "FINANCE_PUT", "savings", event)
    return _json_response(200, {"savingsRecords": normalized})


def _http_finance_pension_put(event, method, path, user_sub, admin_claims):
    del method, path, admin_claims
    body = _parse_json_body(event)
    try:
        normalized = _normalize_pension_sheet_payload(body)
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    table = board_store.records_table()
    existing = _load_pension_records(table)
    merged = _merge_pension_last_updated(normalized, existing)
    failed = _save(table, "pension", merged, event, user_sub, None)
    if failed is not None:
        return failed
    _audit(user_sub, "FINANCE_PUT", "pension", event)
    return _json_response(200, {"pensionRecords": merged})


def _http_finance_accounts_put(event, method, path, user_sub, admin_claims):
    del method, path, admin_claims
    body = _parse_json_body(event)
    try:
        normalized = _normalize_accounts_sheet_payload(body)
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    table = board_store.records_table()
    existing = _load_accounts_records(table)
    merged = _merge_accounts_last_updated(normalized, existing)
    failed = _save(table, "accounts", merged, event, user_sub, None)
    if failed is not None:
        return failed
    _audit(user_sub, "FINANCE_PUT", "accounts", event)
    return _json_response(200, {"accountRecords": merged})


def _http_finance_liabilities_put(event, method, path, user_sub, admin_claims):
    del method, path, admin_claims
    body = _parse_json_body(event)
    try:
        normalized = _normalize_liabilities_sheet_payload(body)
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    table = board_store.records_table()
    existing = _load_liabilities_records(table)
    merged = _merge_liabilities_last_updated(normalized, existing)
    failed = _save(table, "liabilities", merged, event, user_sub, None)
    if failed is not None:
        return failed
    _audit(user_sub, "FINANCE_PUT", "liabilities", event)
    return _json_response(200, {"liabilityRecords": merged})


def _http_finance_allocations_put(event, method, path, user_sub, admin_claims):
    del method, path, admin_claims
    body = _parse_json_body(event)
    table = board_store.records_table()
    allocated_ids = _allocated_expense_ids_for_allocations(table)
    try:
        normalized = _normalize_allocations_sheet_payload(body, allocated_ids)
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    existing = _load_allocation_stored_records(table)
    merged_stored = _merge_allocation_stored_last_updated(normalized, existing)
    failed = _save(table, "allocations", merged_stored, event, user_sub, None)
    if failed is not None:
        return failed
    _audit(user_sub, "FINANCE_PUT", "allocations", event)
    exp_rows, exp_pct = _load_finance_expenses_ledger_with_allocation(table)
    inc_rows = _load_finance_sheet(table, "income", INCOME_RECORD_CATEGORIES)
    allocation_response = _build_allocation_records_for_response(exp_rows, merged_stored, inc_rows, exp_pct)
    return _json_response(200, {"allocationRecords": allocation_response})
