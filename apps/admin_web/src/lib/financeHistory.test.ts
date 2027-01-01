import { describe, expect, it } from "vitest";
import {
  financeHistoryRecordIds,
  financeHistoryValue,
  type FinanceHistoryItem,
} from "./financeHistory";

const accountVersion = (
  recordId: string,
  recordedValue: number,
  changedAt: string,
): FinanceHistoryItem => ({
  sheet: "accounts",
  recordId,
  revision: 1,
  action: "updated",
  changedAt,
  actor: "user:admin",
  source: "admin",
  record: {
    id: recordId,
    description: "HSBC HK current",
    recordedValue,
    currency: "HKD",
  },
});

describe("financeHistoryRecordIds", () => {
  it("collects ids that have at least one stored version", () => {
    const ids = financeHistoryRecordIds([
      accountVersion("ac-1", 120000, "2026-12-01T02:00:00.000Z"),
      accountVersion("ac-1", 128430.5, "2026-12-09T02:00:00.000Z"),
      accountVersion("ac-3", 18250, "2026-12-03T02:00:00.000Z"),
    ]);
    expect([...ids].sort()).toEqual(["ac-1", "ac-3"]);
    expect(ids.has("ac-2")).toBe(false);
  });
});

describe("financeHistoryValue", () => {
  it("reads the accounts current balance from the version after the change", () => {
    expect(
      financeHistoryValue("accounts", accountVersion("ac-1", 128430.5, "2026-12-09T02:00:00.000Z")),
    ).toEqual({ amount: 128430.5, currency: "HKD" });
  });

  it("uses the previous row when the version is a delete", () => {
    const deleted: FinanceHistoryItem = {
      sheet: "accounts",
      recordId: "ac-2",
      revision: 2,
      action: "deleted",
      changedAt: "2026-12-10T02:00:00.000Z",
      actor: "user:admin",
      source: "admin",
      previous: { id: "ac-2", recordedValue: 3120.12, currency: "GBP" },
    };
    expect(financeHistoryValue("accounts", deleted)).toEqual({
      amount: 3120.12,
      currency: "GBP",
    });
  });

  it("reads the sheet amount field for the other versioned lists", () => {
    expect(
      financeHistoryValue("investments", {
        sheet: "investments",
        recordId: "iv-1",
        revision: 1,
        action: "baseline",
        changedAt: "2026-12-01T02:00:00.000Z",
        actor: "user:admin",
        source: "admin",
        record: { id: "iv-1", principalAmount: 415000, currentValue: 512000, currency: "GBP" },
      }),
    ).toEqual({ amount: 512000, currency: "GBP" });
    expect(
      financeHistoryValue("allocations", {
        sheet: "allocations",
        recordId: "ex-4",
        revision: 1,
        action: "updated",
        changedAt: "2026-12-01T02:00:00.000Z",
        actor: "user:admin",
        source: "admin",
        record: { expenseId: "ex-4", accumulatedAmount: 41250, currency: "HKD" },
      }),
    ).toEqual({ amount: 41250, currency: "HKD" });
  });
});
