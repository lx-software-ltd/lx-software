import { INCOME_CATEGORIES } from "../financeTypes";
import type { FinanceAllocationRecord, FinanceLedgerRecord } from "./types";
import { CUSTOM_ALLOCATION_EXPENSE_ID_PREFIX } from "./types";


export function newCustomAllocationExpenseId(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return `${CUSTOM_ALLOCATION_EXPENSE_ID_PREFIX}${crypto.randomUUID()}`;
  }
  return `${CUSTOM_ALLOCATION_EXPENSE_ID_PREFIX}line-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}


/** Shapes the PUT body: linked rows omit description/currency; custom rows include them. */
export function allocationRecordsToApiPayload(
  records: readonly FinanceAllocationRecord[],
): unknown[] {
  return records.map((r) => {
    const isCustom =
      r.isCustomAllocation === true ||
      r.expenseId.startsWith(CUSTOM_ALLOCATION_EXPENSE_ID_PREFIX);
    if (isCustom) {
      const body: Record<string, unknown> = {
        expenseId: r.expenseId,
        description: r.description,
        currency: r.currency,
        accumulatedAmount: r.accumulatedAmount,
      };
      if (r.isIncome === true) {
        body.isIncome = true;
        const m = r.allocationIncomeMonthly;
        if (typeof m === "number" && Number.isFinite(m)) {
          body.allocationIncomeMonthly = m;
        }
      }
      if (r.isPension === true) {
        body.isPension = true;
      }
      if (r.monthlyAppliedMonth) {
        body.monthlyAppliedMonth = r.monthlyAppliedMonth;
      }
      return body;
    }
  const linked: Record<string, unknown> = {
    expenseId: r.expenseId,
    accumulatedAmount: r.accumulatedAmount,
  };
  if (r.isIncome === true) {
    linked.isIncome = true;
  }
  if (r.isPension === true) {
    linked.isPension = true;
  }
  if (r.monthlyAppliedMonth) {
    linked.monthlyAppliedMonth = r.monthlyAppliedMonth;
  }
  return linked;
});
}


export type AllocationMonthlyActionKind = "remove-income" | "add-expenses";

function isCustomAllocationRecord(record: FinanceAllocationRecord): boolean {
  return (
    record.isCustomAllocation === true ||
    record.expenseId.startsWith(CUSTOM_ALLOCATION_EXPENSE_ID_PREFIX)
  );
}

/** Snap binary dust onto cents. Leave a yearly twelfth unrounded so twelve steps recover the year. */
function stableMoneyAmount(amount: number): number {
  const cents = Math.round(amount * 100) / 100;
  if (Math.abs(amount - cents) < 1e-8) return cents;
  return amount;
}

/** UTC calendar month `YYYY-MM`, matching allocation `lastUpdated`. */
export function allocationUtcMonth(now: Date = new Date()): string {
  return now.toISOString().slice(0, 7);
}

function appliedThisMonth(record: FinanceAllocationRecord, month: string): boolean {
  return record.monthlyAppliedMonth === month;
}

function positiveMonthlyAmount(amount: number): boolean {
  return Number.isFinite(amount) && amount > 0;
}

/** Monthly income implied by an allocation tagged {@link FinanceAllocationRecord.isIncome}. */
export function allocationRecordIncomeMonthlyValue(record: FinanceAllocationRecord): number {
  if (record.isIncome !== true) {
    return 0;
  }
  if (isCustomAllocationRecord(record)) {
    const v = record.allocationIncomeMonthly;
    return typeof v === "number" && Number.isFinite(v) ? v : 0;
  }
  const v = record.monthlyAmount;
  return typeof v === "number" && Number.isFinite(v) ? v : 0;
}


/**
 * Synthetic income ledger rows for the Income tab (not persisted on the income sheet;
 * edit tags and amounts on the Allocations tab).
 */
export function syntheticIncomeLedgerRowsFromAllocations(
  allocationRecords: readonly FinanceAllocationRecord[],
): FinanceLedgerRecord[] {
  const category = INCOME_CATEGORIES[0];
  const out: FinanceLedgerRecord[] = [];
  for (const a of allocationRecords) {
    const monthly = allocationRecordIncomeMonthlyValue(a);
    if (!Number.isFinite(monthly) || monthly <= 0) {
      continue;
    }
    out.push({
      id: `__alloc_income__${a.expenseId}`,
      category,
      description: `${a.description} (allocation income)`,
      amount: monthly,
      currency: a.currency,
      amountPeriod: "month",
      ...(a.relatedHouse ? { relatedHouse: a.relatedHouse } : {}),
      isDerivedFromAllocation: true,
    });
  }
  return out;
}


/** Tags shown on an allocation row. Linked rows stay Expenses and add Income when tagged. */
export function allocationTagsCellLabel(record: FinanceAllocationRecord): string {
  const parts: string[] = [];
  if (!isCustomAllocationRecord(record)) {
    parts.push("Expenses");
  }
  if (record.isIncome === true) {
    parts.push("Income");
  }
  if (record.isPension === true) {
    parts.push("Pension");
  }
  if (parts.length === 0) {
    return "—";
  }
  return parts.join(", ");
}

/** Kebab action for one monthly step on an income or expense allocation row. */
export function allocationMonthlyActionKind(
  record: FinanceAllocationRecord,
  month: string = allocationUtcMonth(),
): AllocationMonthlyActionKind | null {
  if (appliedThisMonth(record, month)) {
    return null;
  }
  if (record.isIncome === true) {
    const monthly = allocationRecordIncomeMonthlyValue(record);
    if (!positiveMonthlyAmount(monthly)) return null;
    if (record.accumulatedAmount + 1e-9 < monthly) return null;
    return "remove-income";
  }
  if (!isCustomAllocationRecord(record) && positiveMonthlyAmount(record.monthlyAmount)) {
    return "add-expenses";
  }
  return null;
}


export function allocationMonthlyActionMenu(
  record: FinanceAllocationRecord,
): {
  readonly id: AllocationMonthlyActionKind;
  readonly label: string;
  readonly iconClassName: string;
} | null {
  const kind = allocationMonthlyActionKind(record);
  if (kind === "remove-income") {
    return { id: kind, label: "Remove income", iconClassName: "bi bi-dash-circle" };
  }
  if (kind === "add-expenses") {
    return { id: kind, label: "Add expenses", iconClassName: "bi bi-plus-circle" };
  }
  return null;
}


/** Apply one monthly step to the matching row. Other rows stay unchanged. */
export function applyAllocationMonthlyAction(
  records: readonly FinanceAllocationRecord[],
  expenseId: string,
  month: string = allocationUtcMonth(),
): FinanceAllocationRecord[] {
  return records.map((record) => {
    if (record.expenseId !== expenseId) {
      return record;
    }
    const kind = allocationMonthlyActionKind(record, month);
    if (kind === "remove-income") {
      return {
        ...record,
        accumulatedAmount: stableMoneyAmount(
          record.accumulatedAmount - allocationRecordIncomeMonthlyValue(record),
        ),
        monthlyAppliedMonth: month,
      };
    }
    if (kind === "add-expenses") {
      return {
        ...record,
        accumulatedAmount: stableMoneyAmount(record.accumulatedAmount + record.monthlyAmount),
        monthlyAppliedMonth: month,
      };
    }
    return record;
  });
}

/** Restore the accumulated amount and applied month from before the last monthly step. */
export function undoAllocationMonthlyAction(
  records: readonly FinanceAllocationRecord[],
  expenseId: string,
  previousAmount: number,
  previousMonth: string | undefined,
): FinanceAllocationRecord[] {
  return records.map((record) => {
    if (record.expenseId !== expenseId) return record;
    const next = { ...record, accumulatedAmount: previousAmount };
    if (previousMonth) return { ...next, monthlyAppliedMonth: previousMonth };
    const rest = { ...next };
    delete rest.monthlyAppliedMonth;
    return rest;
  });
}
