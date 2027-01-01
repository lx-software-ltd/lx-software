import {
  buildDerivedExpenseLedgerRowsFromTaggedIncome,
  ledgerMonthlyAmount,
  type FinanceAllocationRecord,
  type FinanceLedgerRecord,
  type FinancePersistedState,
} from "../financeModel";
import { LEDGER_RELATED_HOUSE_OPTIONS } from "../houses";

type StoredRow = Record<string, unknown>;

function storedId(row: StoredRow): string {
  return typeof row.expenseId === "string" ? row.expenseId.trim() : "";
}

function storedAmount(row: StoredRow | undefined): number {
  const raw = row?.accumulatedAmount;
  const amount = typeof raw === "number" ? raw : typeof raw === "string" ? Number(raw) : 0;
  return Number.isFinite(amount) ? amount : 0;
}

function storedLastUpdated(row: StoredRow | undefined): string | undefined {
  return typeof row?.lastUpdated === "string" ? row.lastUpdated : undefined;
}

function linkedAllocationRow(
  expense: FinanceLedgerRecord,
  stored: StoredRow | undefined,
): FinanceAllocationRecord {
  const lastUpdated = storedLastUpdated(stored);
  return {
    expenseId: expense.id,
    description: expense.description,
    monthlyAmount: ledgerMonthlyAmount(expense),
    accumulatedAmount: storedAmount(stored),
    currency: expense.currency,
    ...(expense.relatedHouse ? { relatedHouse: expense.relatedHouse } : {}),
    ...(stored?.isIncome === true ? { isIncome: true as const } : {}),
    ...(stored?.isPension === true ? { isPension: true as const } : {}),
    ...(typeof stored?.monthlyAppliedMonth === "string" && /^\d{4}-\d{2}$/.test(stored.monthlyAppliedMonth)
      ? { monthlyAppliedMonth: stored.monthlyAppliedMonth }
      : {}),
    ...(lastUpdated ? { lastUpdated } : {}),
  };
}

/** Live GET/PUT allocations rebuild linked rows from expenses and keep custom rows. */
export function rebuildMockAllocationRecords(
  finance: FinancePersistedState,
  stored: readonly StoredRow[],
): FinanceAllocationRecord[] {
  const byStored = new Map(stored.map((row) => [storedId(row), row]));
  const linkedIds = new Set<string>();
  const out: FinanceAllocationRecord[] = [];

  for (const expense of finance.expenseRecords) {
    if (expense.isAllocate !== true) continue;
    linkedIds.add(expense.id);
    out.push(linkedAllocationRow(expense, byStored.get(expense.id)));
  }

  const derived = buildDerivedExpenseLedgerRowsFromTaggedIncome(
    finance.incomeRecords,
    finance.expenseIncomeAllocationPercents,
    LEDGER_RELATED_HOUSE_OPTIONS,
  );
  for (const expense of derived) {
    linkedIds.add(expense.id);
    out.push(linkedAllocationRow(expense, byStored.get(expense.id)));
  }

  const expenseIds = new Set(finance.expenseRecords.map((expense) => expense.id));
  for (const expense of derived) expenseIds.add(expense.id);

  for (const row of stored) {
    const expenseId = storedId(row);
    if (!expenseId || linkedIds.has(expenseId) || expenseIds.has(expenseId)) continue;
    const description = typeof row.description === "string" ? row.description.trim() : "";
    if (!description) continue;
    const currency = typeof row.currency === "string" && row.currency ? row.currency : "HKD";
    const lastUpdated = storedLastUpdated(row);
    const isIncome = row.isIncome === true;
    const incomeMonthlyRaw = row.allocationIncomeMonthly;
    const incomeMonthly =
      typeof incomeMonthlyRaw === "number"
        ? incomeMonthlyRaw
        : typeof incomeMonthlyRaw === "string"
          ? Number(incomeMonthlyRaw)
          : undefined;
    out.push({
      expenseId,
      description,
      monthlyAmount: 0,
      accumulatedAmount: storedAmount(row),
      currency,
      isCustomAllocation: true,
      ...(isIncome ? { isIncome: true as const } : {}),
      ...(isIncome && typeof incomeMonthly === "number" && Number.isFinite(incomeMonthly)
        ? { allocationIncomeMonthly: incomeMonthly }
        : {}),
      ...(row.isPension === true ? { isPension: true as const } : {}),
      ...(typeof row.monthlyAppliedMonth === "string" && /^\d{4}-\d{2}$/.test(row.monthlyAppliedMonth)
        ? { monthlyAppliedMonth: row.monthlyAppliedMonth }
        : {}),
      ...(lastUpdated ? { lastUpdated } : {}),
    });
  }

  out.sort(
    (left, right) =>
      left.description.localeCompare(right.description, undefined, { sensitivity: "base" }) ||
      left.expenseId.localeCompare(right.expenseId),
  );
  return out;
}

function allocationStampKey(row: StoredRow, linked: boolean): string {
  if (linked) {
    return JSON.stringify({
      accumulatedAmount: storedAmount(row),
      isIncome: row.isIncome === true,
      isPension: row.isPension === true,
      monthlyAppliedMonth: row.monthlyAppliedMonth ?? null,
    });
  }
  return JSON.stringify({
    description: typeof row.description === "string" ? row.description.trim() : "",
    currency: row.currency ?? "",
    accumulatedAmount: storedAmount(row),
    isIncome: row.isIncome === true,
    allocationIncomeMonthly: row.allocationIncomeMonthly ?? null,
    isPension: row.isPension === true,
    monthlyAppliedMonth: row.monthlyAppliedMonth ?? null,
  });
}

/** Stamp lastUpdated on stored allocation rows the way the live PUT does. */
export function stampMockAllocationLastUpdated(
  previous: readonly StoredRow[],
  incoming: readonly StoredRow[],
  linkedIds: ReadonlySet<string>,
): StoredRow[] {
  const today = new Date().toISOString().slice(0, 10);
  const before = new Map(previous.map((row) => [storedId(row), row]));
  return incoming.map((row) => {
    const id = storedId(row);
    const prev = before.get(id);
    const linked = linkedIds.has(id);
    if (prev && allocationStampKey(prev, linked) === allocationStampKey(row, linked)) {
      const kept = storedLastUpdated(prev);
      return kept ? { ...row, lastUpdated: kept } : { ...row };
    }
    return { ...row, lastUpdated: today };
  });
}

export function mockLinkedAllocationIds(finance: FinancePersistedState): Set<string> {
  const ids = new Set<string>();
  for (const expense of finance.expenseRecords) {
    if (expense.isAllocate === true) ids.add(expense.id);
  }
  for (const expense of buildDerivedExpenseLedgerRowsFromTaggedIncome(
    finance.incomeRecords,
    finance.expenseIncomeAllocationPercents,
    LEDGER_RELATED_HOUSE_OPTIONS,
  )) {
    ids.add(expense.id);
  }
  return ids;
}
