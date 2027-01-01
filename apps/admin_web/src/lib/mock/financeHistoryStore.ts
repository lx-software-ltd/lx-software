import type { FinanceHistoryItem } from "../financeHistory";
import { isFinanceHistorySheet } from "../financeHistory";

type Row = Record<string, unknown>;

export function mockFinanceRecordId(sheet: string, row: Row): string {
  const raw = sheet === "allocations" ? row.expenseId : row.id;
  return typeof raw === "string" ? raw : "";
}

export function appendMockFinanceHistory(
  history: FinanceHistoryItem[],
  sheet: string,
  previous: readonly Row[],
  next: readonly Row[],
): void {
  if (!isFinanceHistorySheet(sheet)) return;
  const before = new Map(previous.map((row) => [mockFinanceRecordId(sheet, row), row]));
  const after = new Map(next.map((row) => [mockFinanceRecordId(sheet, row), row]));
  const ids = new Set([...before.keys(), ...after.keys()].filter(Boolean));
  const changedAt = new Date().toISOString();
  let revision =
    history.reduce((max, item) => (item.sheet === sheet ? Math.max(max, item.revision) : max), 0) + 1;

  for (const id of ids) {
    const prev = before.get(id);
    const curr = after.get(id);
    if (prev && curr && sameRow(prev, curr)) continue;
    const action = !prev ? "created" : !curr ? "deleted" : "updated";
    history.push({
      sheet,
      recordId: id,
      revision,
      action,
      changedAt,
      actor: "user:mock-admin",
      source: "admin",
      ...(curr ? { record: curr } : {}),
      ...(prev ? { previous: prev } : {}),
    });
    revision += 1;
  }
}

/** Match the live save: a changed row gets today's UTC date, an unchanged row keeps its date. */
export function stampMockLastUpdated(
  sheet: string,
  previous: readonly Row[],
  next: readonly Row[],
): Row[] {
  const today = new Date().toISOString().slice(0, 10);
  const before = new Map(previous.map((row) => [mockFinanceRecordId(sheet, row), row]));
  return next.map((row) => {
    const prev = before.get(mockFinanceRecordId(sheet, row));
    if (prev && sameRow(prev, row)) {
      const kept = prev.lastUpdated;
      return typeof kept === "string" ? { ...row, lastUpdated: kept } : { ...row };
    }
    return { ...row, lastUpdated: today };
  });
}

function sameRow(left: Row, right: Row): boolean {
  return JSON.stringify(stripUpdated(left)) === JSON.stringify(stripUpdated(right));
}

function stripUpdated(row: Row): Row {
  const rest = { ...row };
  delete rest.lastUpdated;
  return rest;
}
