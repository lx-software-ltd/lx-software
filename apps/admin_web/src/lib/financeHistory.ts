import { adminFetchJson } from "./apiAdminClient";

export const FINANCE_HISTORY_SHEETS = [
  "income",
  "expenses",
  "investments",
  "savings",
  "pension",
  "accounts",
  "liabilities",
  "allocations",
] as const;

export type FinanceHistorySheet = (typeof FINANCE_HISTORY_SHEETS)[number];

export type FinanceHistoryItem = {
  readonly sheet: string;
  readonly recordId: string;
  readonly revision: number;
  readonly action: string;
  readonly changedAt: string;
  readonly actor?: string;
  readonly source?: string;
  readonly record?: Readonly<Record<string, unknown>>;
  readonly previous?: Readonly<Record<string, unknown>>;
};

export type FinanceHistoryPage = {
  readonly sheet: string;
  readonly revision: number;
  readonly items: readonly FinanceHistoryItem[];
  readonly nextCursor?: string;
};

export type FinanceHistoryValue = {
  readonly amount: number;
  readonly currency: string;
};

const VALUE_FIELD: Record<FinanceHistorySheet, string> = {
  income: "amount",
  expenses: "amount",
  investments: "currentValue",
  savings: "value",
  pension: "value",
  accounts: "recordedValue",
  liabilities: "outstandingBalance",
  allocations: "accumulatedAmount",
};

export function isFinanceHistorySheet(value: string): value is FinanceHistorySheet {
  return (FINANCE_HISTORY_SHEETS as readonly string[]).includes(value);
}

export function financeHistoryRecordIds(
  items: readonly FinanceHistoryItem[],
): ReadonlySet<string> {
  return new Set(items.map((item) => item.recordId).filter(Boolean));
}

export function financeHistoryValue(
  sheet: FinanceHistorySheet,
  item: FinanceHistoryItem,
): FinanceHistoryValue | null {
  const row = item.action === "deleted" ? item.previous : (item.record ?? item.previous);
  if (!row) return null;
  const currency = typeof row.currency === "string" && row.currency ? row.currency : "HKD";
  const primary = numberField(row[VALUE_FIELD[sheet]]);
  if (primary !== null) return { amount: primary, currency };
  if (sheet === "investments") {
    const principal = numberField(row.principalAmount);
    if (principal !== null) return { amount: principal, currency };
  }
  return null;
}

function numberField(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export async function fetchFinanceHistory(
  sheet: FinanceHistorySheet,
  recordId?: string,
): Promise<readonly FinanceHistoryItem[]> {
  const items: FinanceHistoryItem[] = [];
  let cursor: string | undefined;
  do {
    const params = new URLSearchParams({
      sheet,
      limit: "200",
      order: recordId ? "desc" : "asc",
    });
    if (recordId) params.set("recordId", recordId);
    if (cursor) params.set("cursor", cursor);
    const page = await adminFetchJson<FinanceHistoryPage>(
      `/v1/admin/finance/history?${params.toString()}`,
    );
    items.push(...page.items);
    cursor = page.nextCursor;
  } while (cursor);
  return items;
}
