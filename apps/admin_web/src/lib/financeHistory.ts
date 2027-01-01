import { adminFetchJson } from "./apiAdminClient";
import { formatDateUtc, formatMoneyAmount } from "./formatDisplay";
import {
  investmentRecordFiatNotionalInQuoteCurrency,
  isInvestmentMarketPriced,
} from "./finance/investments";
import type { FinanceInvestmentRecord } from "./finance/types";
import type { InvestmentCategory } from "./financeTypes";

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
  readonly note?: string;
};

export type FinanceDeletedHistoryRecord = {
  readonly recordId: string;
  readonly title: string;
};

const VALUE_FIELD: Record<FinanceHistorySheet, string> = {
  income: "amount",
  expenses: "amount",
  investments: "principalAmount",
  savings: "value",
  pension: "value",
  accounts: "recordedValue",
  liabilities: "outstandingBalance",
  allocations: "accumulatedAmount",
};

const FIELD_LABEL: Record<string, string> = {
  description: "Description",
  recordedValue: "Value",
  amount: "Value",
  value: "Value",
  principalAmount: "Principal",
  currentValue: "Value",
  outstandingBalance: "Value",
  accumulatedAmount: "Value",
  unit: "Units",
  accountType: "Type",
  billingCycleDay: "Billing day",
  amountPeriod: "Period",
  currency: "Currency",
  category: "Category",
  provider: "Provider",
  fund: "Fund",
  deposit: "Deposit",
  lastStatementAmount: "Statement",
};

const TITLE_FIELD = ["description", "provider", "fund", "deposit", "category"] as const;

let financeHistorySavedAt = 0;

export function markFinanceHistorySaved(): void {
  financeHistorySavedAt = Date.now();
}

export function financeHistorySavedRecently(): boolean {
  return Date.now() - financeHistorySavedAt < 3000;
}

export function isFinanceHistorySheet(value: string): value is FinanceHistorySheet {
  return (FINANCE_HISTORY_SHEETS as readonly string[]).includes(value);
}

export function financeHistoryWorthShowing(items: readonly FinanceHistoryItem[]): boolean {
  return items.some((item) => item.action !== "baseline");
}

export function financeHistoryDate(iso: string): string {
  return formatDateUtc(iso);
}

export function financeHistoryValue(
  sheet: FinanceHistorySheet,
  item: FinanceHistoryItem,
): FinanceHistoryValue | null {
  const row = historyRow(item);
  if (!row) return null;
  const currency = typeof row.currency === "string" && row.currency ? row.currency : "HKD";
  if (sheet === "investments") return investmentHistoryValue(row, currency);
  const stored = numberField(row[VALUE_FIELD[sheet]]);
  if (stored === null) return null;
  if ((sheet === "income" || sheet === "expenses") && row.amountPeriod === "year") {
    return {
      amount: stored / 12,
      currency,
      note: `Yearly ${formatMoneyAmount(stored, currency)}`,
    };
  }
  return { amount: stored, currency };
}

export function financeHistoryChange(item: FinanceHistoryItem): string {
  if (item.action === "baseline") return "Snapshot when history started";
  if (item.action === "created") return "Created";
  if (item.action === "deleted") return "Deleted";
  if (item.action === "resync") return "Corrected to match the sheet";
  const record = item.record;
  const previous = item.previous;
  if (!record || !previous) return "Updated";
  const labels: string[] = [];
  for (const key of Object.keys({ ...previous, ...record }).sort()) {
    if (key === "id" || key === "expenseId" || key === "lastUpdated") continue;
    if (sameField(previous[key], record[key])) continue;
    const label = FIELD_LABEL[key] ?? key;
    if (!labels.includes(label)) labels.push(label);
  }
  return labels.length > 0 ? labels.join(", ") : "Updated";
}

export function financeDeletedHistoryRecords(
  items: readonly FinanceHistoryItem[],
): readonly FinanceDeletedHistoryRecord[] {
  const latest = new Map<string, FinanceHistoryItem>();
  for (const item of items) {
    const current = latest.get(item.recordId);
    if (!current || item.revision >= current.revision) latest.set(item.recordId, item);
  }
  const deleted: FinanceDeletedHistoryRecord[] = [];
  for (const item of latest.values()) {
    if (item.action !== "deleted") continue;
    deleted.push({ recordId: item.recordId, title: historyTitle(item) });
  }
  return deleted.sort((left, right) => left.title.localeCompare(right.title));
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

export async function fetchFinanceRecordHistory(
  sheet: FinanceHistorySheet,
  recordId: string,
): Promise<readonly FinanceHistoryItem[]> {
  let items = await fetchFinanceHistory(sheet, recordId);
  if (!financeHistorySavedRecently()) return items;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    await delay(250);
    items = await fetchFinanceHistory(sheet, recordId);
  }
  return items;
}

function historyRow(item: FinanceHistoryItem): Readonly<Record<string, unknown>> | undefined {
  return item.action === "deleted" ? item.previous : (item.record ?? item.previous);
}

function investmentHistoryValue(
  row: Readonly<Record<string, unknown>>,
  currency: string,
): FinanceHistoryValue | null {
  const record = investmentRecordFromHistory(row, currency);
  if (!record) {
    const principal = numberField(row.principalAmount);
    return principal === null ? null : { amount: principal, currency };
  }
  const amount = investmentRecordFiatNotionalInQuoteCurrency(record);
  if (!Number.isFinite(amount)) return null;
  if (isInvestmentMarketPriced(record)) {
    return { amount, currency, note: "Live price is not stored" };
  }
  return { amount, currency };
}

function investmentRecordFromHistory(
  row: Readonly<Record<string, unknown>>,
  currency: string,
): FinanceInvestmentRecord | null {
  const principal = numberField(row.principalAmount);
  if (principal === null || typeof row.category !== "string") return null;
  const unit = numberField(row.unit);
  const currentValue = numberField(row.currentValue);
  return {
    id: typeof row.id === "string" ? row.id : "",
    category: row.category as InvestmentCategory,
    currency,
    assetType: row.assetType === "Fixed" ? "Fixed" : "Liquid",
    provider: typeof row.provider === "string" ? row.provider : "",
    principalAmount: principal,
    ...(unit !== null ? { unit } : {}),
    ...(currentValue !== null ? { currentValue } : {}),
    ...(typeof row.ticker === "string" ? { ticker: row.ticker } : {}),
    ...(typeof row.cryptoCurrency === "string" ? { cryptoCurrency: row.cryptoCurrency } : {}),
  };
}

function historyTitle(item: FinanceHistoryItem): string {
  const row = historyRow(item);
  if (row) {
    for (const key of TITLE_FIELD) {
      const value = row[key];
      if (typeof value === "string" && value.trim()) return value.trim();
    }
  }
  return item.recordId;
}

function numberField(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function sameField(left: unknown, right: unknown): boolean {
  return JSON.stringify(left) === JSON.stringify(right);
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}
