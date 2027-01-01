"""Allocation row sanitize, merge, and response rebuild."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from contract_constants import (
    DEFAULT_FINANCE_CURRENCY,
    FINANCE_HOUSE_KEYS,
    INCOME_RECORD_CATEGORIES,
    MAX_FINANCE_DESCRIPTION,
    MAX_LEDGER_RECORDS,
)
from ddb_convert import _from_ddb_nested
from finance_store import (
    _coerce_finance_currency_value,
    _derived_expense_rows_from_tagged_income,
    _finance_sheet_ddb_key,
    _is_calendar_date_string,
    _ledger_row_monthly_amount,
    _load_finance_expenses_ledger_with_allocation,
    _load_finance_sheet,
    _require_supported_currency,
)


def _monthly_applied_month(row: dict[str, Any]) -> str | None:
    """UTC month `YYYY-MM` when the allocations kebab applied one monthly amount."""
    raw = row.get("monthlyAppliedMonth")
    if not isinstance(raw, str) or len(raw) != 7 or raw[4] != "-":
        return None
    year, month = raw[:4], raw[5:]
    if not (year.isdigit() and month.isdigit()):
        return None
    month_n = int(month)
    if month_n < 1 or month_n > 12:
        return None
    return raw


def _allocated_expense_ids_for_allocations(table: Any) -> frozenset[str]:
    """Real expense rows tagged Allocate plus synthetic derived allocation lines."""
    exp_rows, perc = _load_finance_expenses_ledger_with_allocation(table)
    inc = _load_finance_sheet(table, "income", INCOME_RECORD_CATEGORIES)
    derived = _derived_expense_rows_from_tagged_income(inc, perc)
    ids: set[str] = {str(r["id"]) for r in exp_rows if isinstance(r, dict) and r.get("isAllocate")}
    ids |= {str(r["id"]) for r in derived}
    return frozenset(ids)


_CUSTOM_ALLOCATION_EXPENSE_ID_PREFIX = "__custom__"


def _is_custom_allocation_expense_id(eid: str) -> bool:
    if not isinstance(eid, str) or not eid.strip():
        return False
    s = eid.strip()
    if not s.startswith(_CUSTOM_ALLOCATION_EXPENSE_ID_PREFIX):
        return False
    rest = s[len(_CUSTOM_ALLOCATION_EXPENSE_ID_PREFIX) :].strip()
    if len(rest) < 32:
        return False
    try:
        uuid.UUID(rest)
    except ValueError:
        return False
    return True


def _sanitize_allocation_stored_list(raw: Any) -> list[dict[str, Any]]:
    """Coerce persisted allocation rows (linked expense/derived or custom)."""
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        eid_raw = row.get("expenseId")
        if not isinstance(eid_raw, str) or not eid_raw.strip():
            continue
        eid = eid_raw.strip()
        amt = row.get("accumulatedAmount")
        if isinstance(amt, Decimal):
            amt_f = float(amt)
        elif isinstance(amt, (int, float)) and not isinstance(amt, bool):
            amt_f = float(amt)
        elif isinstance(amt, str):
            try:
                amt_f = float(amt)
            except ValueError:
                continue
        else:
            continue
        if abs(amt_f) > 1e15:
            continue
        lu = row.get("lastUpdated")
        last_u: str | None = lu if isinstance(lu, str) and _is_calendar_date_string(lu) else None
        if _is_custom_allocation_expense_id(eid):
            desc_raw = row.get("description")
            if not isinstance(desc_raw, str) or not desc_raw.strip():
                continue
            d = desc_raw.strip()
            if len(d) > MAX_FINANCE_DESCRIPTION:
                d = d[:MAX_FINANCE_DESCRIPTION]
            cur = _coerce_finance_currency_value(row.get("currency"), DEFAULT_FINANCE_CURRENCY)
            rec: dict[str, Any] = {
                "expenseId": eid,
                "description": d,
                "currency": cur,
                "accumulatedAmount": amt_f,
            }
            if row.get("isIncome") is True:
                rec["isIncome"] = True
                aim = row.get("allocationIncomeMonthly")
                aim_f: float | None = None
                if isinstance(aim, Decimal):
                    aim_f = float(aim)
                elif isinstance(aim, (int, float)) and not isinstance(aim, bool):
                    aim_f = float(aim)
                elif isinstance(aim, str):
                    try:
                        aim_f = float(aim)
                    except ValueError:
                        aim_f = None
                if aim_f is not None and aim_f == aim_f and abs(aim_f) <= 1e15:
                    rec["allocationIncomeMonthly"] = aim_f
            if row.get("isPension") is True:
                rec["isPension"] = True
            applied = _monthly_applied_month(row)
            if applied is not None:
                rec["monthlyAppliedMonth"] = applied
            if last_u is not None:
                rec["lastUpdated"] = last_u
            out.append(rec)
        else:
            rec = {"expenseId": eid, "accumulatedAmount": amt_f}
            if row.get("isIncome") is True:
                rec["isIncome"] = True
            if row.get("isPension") is True:
                rec["isPension"] = True
            applied = _monthly_applied_month(row)
            if applied is not None:
                rec["monthlyAppliedMonth"] = applied
            if last_u is not None:
                rec["lastUpdated"] = last_u
            out.append(rec)
    return out


def _load_allocation_stored_records(table: Any) -> list[dict[str, Any]]:
    res = table.get_item(Key=_finance_sheet_ddb_key("allocations"))
    item = res.get("Item")
    if not item:
        return []
    payload = {k: v for k, v in item.items() if k not in ("pk", "sk")}
    nested = _from_ddb_nested(payload)
    if not isinstance(nested, dict):
        return []
    return _sanitize_allocation_stored_list(nested.get("records"))


def _custom_allocation_row_signature(row: dict[str, Any]) -> tuple[Any, ...]:
    desc = row.get("description")
    d = desc.strip() if isinstance(desc, str) else ""
    cur = str(row.get("currency") or DEFAULT_FINANCE_CURRENCY)
    inc = row.get("isIncome") is True
    aim: float | None = None
    if inc:
        raw = row.get("allocationIncomeMonthly")
        if isinstance(raw, Decimal):
            aim = float(raw)
        elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
            aim = float(raw)
        elif isinstance(raw, str):
            try:
                aim = float(raw)
            except ValueError:
                aim = None
    return (
        d,
        cur,
        float(row.get("accumulatedAmount", 0.0)),
        inc,
        aim,
        row.get("isPension") is True,
        _monthly_applied_month(row),
    )


def _merge_allocation_stored_last_updated(
    normalized: list[dict[str, Any]],
    existing: list[dict[str, Any]],
    *,
    today_iso: str | None = None,
) -> list[dict[str, Any]]:
    """Persisted shape: linked rows have expenseId + accumulatedAmount; custom rows add description + currency."""
    today = today_iso or datetime.now(timezone.utc).date().isoformat()
    by_id = {r["expenseId"]: r for r in existing}
    out: list[dict[str, Any]] = []
    for row in normalized:
        eid = row["expenseId"]
        amt = float(row["accumulatedAmount"])
        if _is_custom_allocation_expense_id(eid):
            desc = str(row.get("description", "")).strip()
            cur = _coerce_finance_currency_value(row.get("currency"), DEFAULT_FINANCE_CURRENCY)
            merged: dict[str, Any] = {
                "expenseId": eid,
                "description": desc,
                "currency": cur,
                "accumulatedAmount": amt,
            }
            if row.get("isIncome") is True:
                merged["isIncome"] = True
                aim_raw = row.get("allocationIncomeMonthly")
                if isinstance(aim_raw, Decimal):
                    merged["allocationIncomeMonthly"] = float(aim_raw)
                elif isinstance(aim_raw, (int, float)) and not isinstance(aim_raw, bool):
                    merged["allocationIncomeMonthly"] = float(aim_raw)
                elif isinstance(aim_raw, str):
                    try:
                        merged["allocationIncomeMonthly"] = float(aim_raw)
                    except ValueError:
                        pass
            if row.get("isPension") is True:
                merged["isPension"] = True
            applied = _monthly_applied_month(row)
            if applied is not None:
                merged["monthlyAppliedMonth"] = applied
            prev = by_id.get(eid)
            if prev is None:
                merged["lastUpdated"] = today
            elif _custom_allocation_row_signature(prev) == _custom_allocation_row_signature(merged):
                lu = prev.get("lastUpdated")
                if isinstance(lu, str) and _is_calendar_date_string(lu):
                    merged["lastUpdated"] = lu
            else:
                merged["lastUpdated"] = today
            out.append(merged)
        else:
            merged = {"expenseId": eid, "accumulatedAmount": amt}
            if row.get("isIncome") is True:
                merged["isIncome"] = True
            if row.get("isPension") is True:
                merged["isPension"] = True
            applied = _monthly_applied_month(row)
            if applied is not None:
                merged["monthlyAppliedMonth"] = applied
            prev = by_id.get(eid)
            prev_inc = prev.get("isIncome") is True if prev else False
            new_inc = merged.get("isIncome") is True
            prev_pen = prev.get("isPension") is True if prev else False
            new_pen = merged.get("isPension") is True
            prev_month = _monthly_applied_month(prev) if prev else None
            if prev is None:
                if amt != 0.0 or new_inc or new_pen or applied is not None:
                    merged["lastUpdated"] = today
            else:
                prev_amt = float(prev.get("accumulatedAmount", 0.0))
                amt_same = abs(prev_amt - amt) < 1e-9
                inc_same = prev_inc == new_inc
                pen_same = prev_pen == new_pen
                month_same = prev_month == applied
                if amt_same and inc_same and pen_same and month_same:
                    lu = prev.get("lastUpdated")
                    if isinstance(lu, str) and _is_calendar_date_string(lu):
                        merged["lastUpdated"] = lu
                else:
                    merged["lastUpdated"] = today
            out.append(merged)
    return out


def _normalize_allocations_sheet_payload(
    body: dict[str, Any],
    allocated_expense_ids: frozenset[str],
) -> list[dict[str, Any]]:
    if not isinstance(body, dict):
        raise ValueError("Body must be a JSON object")
    raw = body.get("allocationRecords")
    if not isinstance(raw, list):
        raise ValueError("allocationRecords must be an array")
    if len(raw) > MAX_LEDGER_RECORDS:
        raise ValueError(f"At most {MAX_LEDGER_RECORDS} records allowed in allocationRecords")
    seen: set[str] = set()
    linked_out: list[dict[str, Any]] = []
    custom_out: list[dict[str, Any]] = []
    linked_seen: set[str] = set()
    for i, row in enumerate(raw):
        if not isinstance(row, dict):
            raise ValueError(f"allocationRecords[{i}] must be an object")
        eid_raw = row.get("expenseId")
        if not isinstance(eid_raw, str) or not eid_raw.strip():
            raise ValueError(f"allocationRecords[{i}].expenseId is required")
        eid = eid_raw.strip()
        if eid in seen:
            raise ValueError(f"allocationRecords[{i}].expenseId is duplicated")
        seen.add(eid)
        amt_raw = row.get("accumulatedAmount")
        if isinstance(amt_raw, Decimal):
            amt_f = float(amt_raw)
        elif isinstance(amt_raw, (int, float)) and not isinstance(amt_raw, bool):
            amt_f = float(amt_raw)
        elif isinstance(amt_raw, str):
            try:
                amt_f = float(amt_raw)
            except ValueError as exc:
                raise ValueError(f"allocationRecords[{i}].accumulatedAmount must be a number") from exc
        else:
            raise ValueError(f"allocationRecords[{i}].accumulatedAmount must be a number")
        if abs(amt_f) > 1e15:
            raise ValueError(f"allocationRecords[{i}].accumulatedAmount out of range")
        if _is_custom_allocation_expense_id(eid):
            desc = row.get("description")
            if not isinstance(desc, str) or not desc.strip():
                raise ValueError(f"allocationRecords[{i}].description is required for custom allocations")
            d = desc.strip()
            if len(d) > MAX_FINANCE_DESCRIPTION:
                raise ValueError(f"allocationRecords[{i}].description is too long")
            cur = _require_supported_currency(
                row.get("currency", DEFAULT_FINANCE_CURRENCY),
                f"allocationRecords[{i}].currency",
            )
            is_inc = row.get("isIncome") is True
            rec_c: dict[str, Any] = {
                "expenseId": eid,
                "description": d,
                "currency": cur,
                "accumulatedAmount": amt_f,
            }
            if is_inc:
                aim_raw = row.get("allocationIncomeMonthly")
                if isinstance(aim_raw, Decimal):
                    aim_f = float(aim_raw)
                elif isinstance(aim_raw, (int, float)) and not isinstance(aim_raw, bool):
                    aim_f = float(aim_raw)
                elif isinstance(aim_raw, str):
                    try:
                        aim_f = float(aim_raw)
                    except ValueError as exc:
                        raise ValueError(f"allocationRecords[{i}].allocationIncomeMonthly must be a number") from exc
                else:
                    raise ValueError(
                        f"allocationRecords[{i}].allocationIncomeMonthly is required when isIncome is true"
                    )
                if aim_f != aim_f or abs(aim_f) > 1e15:
                    raise ValueError(f"allocationRecords[{i}].allocationIncomeMonthly out of range")
                if aim_f <= 0:
                    raise ValueError(
                        f"allocationRecords[{i}].allocationIncomeMonthly must be positive when isIncome is true"
                    )
                rec_c["isIncome"] = True
                rec_c["allocationIncomeMonthly"] = aim_f
            if row.get("isPension") is True:
                rec_c["isPension"] = True
            applied = _monthly_applied_month(row)
            if applied is not None:
                rec_c["monthlyAppliedMonth"] = applied
            custom_out.append(rec_c)
        else:
            if eid not in allocated_expense_ids:
                raise ValueError(f"allocationRecords[{i}].expenseId is not an allocated or derived allocation line")
            linked_seen.add(eid)
            rec_l: dict[str, Any] = {"expenseId": eid, "accumulatedAmount": amt_f}
            if row.get("isIncome") is True:
                rec_l["isIncome"] = True
            if row.get("isPension") is True:
                rec_l["isPension"] = True
            applied = _monthly_applied_month(row)
            if applied is not None:
                rec_l["monthlyAppliedMonth"] = applied
            linked_out.append(rec_l)
    if linked_seen != allocated_expense_ids:
        missing = allocated_expense_ids - linked_seen
        extra = linked_seen - allocated_expense_ids
        parts: list[str] = []
        if missing:
            parts.append(f"missing expenseIds: {', '.join(sorted(missing))}")
        if extra:
            parts.append(f"unexpected expenseIds: {', '.join(sorted(extra))}")
        raise ValueError(
            "allocationRecords must include exactly one entry per allocated expense "
            "and derived allocation line" + (f" ({'; '.join(parts)})" if parts else "")
        )
    return linked_out + custom_out


def _build_allocation_records_for_response(
    expense_rows: list[dict[str, Any]],
    stored: list[dict[str, Any]],
    income_rows: list[dict[str, Any]],
    expense_allocation_percents: dict[str, float],
) -> list[dict[str, Any]]:
    """Merge tagged expenses, derived lines, and custom allocation rows."""
    by_stored = {r["expenseId"]: r for r in stored}
    out: list[dict[str, Any]] = []

    def append_linked_allocation_row(er: dict[str, Any]) -> None:
        eid = str(er["id"])
        st = by_stored.get(eid, {})
        acc = float(st.get("accumulatedAmount", 0.0))
        lu = st.get("lastUpdated")
        last_u: str | None = lu if isinstance(lu, str) and _is_calendar_date_string(lu) else None
        row_out: dict[str, Any] = {
            "expenseId": eid,
            "description": er["description"],
            "monthlyAmount": _ledger_row_monthly_amount(er),
            "accumulatedAmount": acc,
            "currency": er["currency"],
            "isCustomAllocation": False,
        }
        rh = er.get("relatedHouse")
        if rh in FINANCE_HOUSE_KEYS:
            row_out["relatedHouse"] = rh
        if st.get("isIncome") is True:
            row_out["isIncome"] = True
        if st.get("isPension") is True:
            row_out["isPension"] = True
        applied = _monthly_applied_month(st)
        if applied is not None:
            row_out["monthlyAppliedMonth"] = applied
        if last_u is not None:
            row_out["lastUpdated"] = last_u
        out.append(row_out)

    for er in expense_rows:
        if not er.get("isAllocate"):
            continue
        append_linked_allocation_row(er)
    derived = _derived_expense_rows_from_tagged_income(income_rows, expense_allocation_percents)
    for er in derived:
        append_linked_allocation_row(er)
    for st in stored:
        eid = str(st.get("expenseId", ""))
        if not _is_custom_allocation_expense_id(eid):
            continue
        desc = st.get("description")
        if not isinstance(desc, str) or not desc.strip():
            continue
        cur = _coerce_finance_currency_value(st.get("currency"), DEFAULT_FINANCE_CURRENCY)
        acc = float(st.get("accumulatedAmount", 0.0))
        lu = st.get("lastUpdated")
        last_u: str | None = lu if isinstance(lu, str) and _is_calendar_date_string(lu) else None
        is_inc = st.get("isIncome") is True
        aim = 0.0
        if is_inc:
            raw_aim = st.get("allocationIncomeMonthly")
            if isinstance(raw_aim, Decimal):
                aim = float(raw_aim)
            elif isinstance(raw_aim, (int, float)) and not isinstance(raw_aim, bool):
                aim = float(raw_aim)
            elif isinstance(raw_aim, str):
                try:
                    aim = float(raw_aim)
                except ValueError:
                    aim = 0.0
            else:
                aim = 0.0
        row_out: dict[str, Any] = {
            "expenseId": eid,
            "description": desc.strip(),
            "monthlyAmount": 0.0,
            "accumulatedAmount": acc,
            "currency": cur,
            "isCustomAllocation": True,
        }
        if is_inc:
            row_out["isIncome"] = True
            row_out["allocationIncomeMonthly"] = aim
        if st.get("isPension") is True:
            row_out["isPension"] = True
        applied = _monthly_applied_month(st)
        if applied is not None:
            row_out["monthlyAppliedMonth"] = applied
        if last_u is not None:
            row_out["lastUpdated"] = last_u
        out.append(row_out)
    out.sort(key=lambda r: (str(r["description"]).lower(), str(r["expenseId"])))
    return out
