import { compareBy } from "../compareBy";
import { formatDateUtc } from "../formatDisplay";
import { allocationTagsCellLabel, allocationUtcMonth } from "./allocations";
import type { FinanceAllocationRecord } from "./types";

export type AllocSortKey = "desc" | "monthly" | "accum" | "ccy" | "last";

export function allocationLastUpdatedDisplay(lastUpdated: string | undefined): string {
  if (!lastUpdated) {
    return "—";
  }
  return formatDateUtc(`${lastUpdated}T00:00:00.000Z`);
}

export function allocationTagsDisplay(record: FinanceAllocationRecord): string {
  const tags = allocationTagsCellLabel(record);
  if (record.monthlyAppliedMonth !== allocationUtcMonth()) return tags;
  return tags === "—" ? "Applied this month" : `${tags}, Applied this month`;
}

export function compareAllocations(
  a: FinanceAllocationRecord,
  b: FinanceAllocationRecord,
  sortKey: AllocSortKey,
  sortDir: "asc" | "desc",
): number {
  return compareBy(
    a,
    b,
    sortDir,
    (left, right) => {
      switch (sortKey) {
        case "desc":
          return left.description.localeCompare(right.description, undefined, { sensitivity: "base" });
        case "monthly":
          return left.monthlyAmount === right.monthlyAmount
            ? 0
            : left.monthlyAmount < right.monthlyAmount
              ? -1
              : 1;
        case "accum":
          return left.accumulatedAmount === right.accumulatedAmount
            ? 0
            : left.accumulatedAmount < right.accumulatedAmount
              ? -1
              : 1;
        case "ccy":
          return left.currency.localeCompare(right.currency, undefined, { sensitivity: "base" });
        case "last": {
          const sa = left.lastUpdated ?? "";
          const sb = right.lastUpdated ?? "";
          if (!sa && !sb) return 0;
          if (!sa) return 1;
          if (!sb) return -1;
          return sa.localeCompare(sb);
        }
        default:
          return 0;
      }
    },
    (left, right) => left.expenseId.localeCompare(right.expenseId),
  );
}

/** Linked row patch from editor: optional Income and Pension tags (omit when unchecked). */
export function linkedStoredRowPatch(
  row: FinanceAllocationRecord,
  accumulatedAmount: number,
  flags: { readonly isIncome: boolean; readonly isPension: boolean },
): FinanceAllocationRecord {
  return {
    expenseId: row.expenseId,
    description: row.description,
    monthlyAmount: row.monthlyAmount,
    accumulatedAmount,
    currency: row.currency,
    ...(row.lastUpdated !== undefined ? { lastUpdated: row.lastUpdated } : {}),
    ...(row.relatedHouse !== undefined ? { relatedHouse: row.relatedHouse } : {}),
    ...(flags.isIncome ? { isIncome: true as const } : {}),
    ...(flags.isPension ? { isPension: true as const } : {}),
    ...(row.monthlyAppliedMonth ? { monthlyAppliedMonth: row.monthlyAppliedMonth } : {}),
  };
}

export function allocationMonthlyColumnDisplay(
  row: FinanceAllocationRecord,
): { readonly kind: "dash" } | { readonly kind: "amount"; readonly value: number; readonly currency: string } {
  if (row.isCustomAllocation === true) {
    if (row.isIncome === true) {
      return {
        kind: "amount",
        value: row.allocationIncomeMonthly ?? 0,
        currency: row.currency,
      };
    }
    return { kind: "dash" };
  }
  return { kind: "amount", value: row.monthlyAmount, currency: row.currency };
}
