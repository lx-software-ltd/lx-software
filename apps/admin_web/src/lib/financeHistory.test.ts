import { describe, expect, it } from "vitest";
import {
  financeDeletedHistoryRecords,
  financeHistoryChange,
  financeHistoryDate,
  financeHistoryWorthShowing,
  financeHistoryValue,
  type FinanceHistoryItem,
} from "./financeHistory";

const accountVersion = (
  recordId: string,
  recordedValue: number,
  changedAt: string,
  action = "updated",
): FinanceHistoryItem => ({
  sheet: "accounts",
  recordId,
  revision: 1,
  action,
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

describe("financeHistoryWorthShowing", () => {
  it("hides a record whose only version is the opening baseline", () => {
    expect(financeHistoryWorthShowing([accountVersion("ac-2", 3120, "2026-12-01T02:00:00.000Z", "baseline")])).toBe(
      false,
    );
    expect(financeHistoryWorthShowing([])).toBe(false);
  });

  it("shows a record that was created or changed after history started", () => {
    expect(
      financeHistoryWorthShowing([
        accountVersion("ac-1", 120000, "2026-11-01T02:00:00.000Z", "baseline"),
        accountVersion("ac-1", 128430.5, "2026-12-09T02:00:00.000Z"),
      ]),
    ).toBe(true);
    expect(financeHistoryWorthShowing([accountVersion("ac-4", 640, "2026-12-02T02:00:00.000Z", "created")])).toBe(
      true,
    );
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

  it("uses the stored investment notional and does not treat an ETF principal as a live price", () => {
    expect(
      financeHistoryValue("investments", {
        sheet: "investments",
        recordId: "iv-1",
        revision: 1,
        action: "baseline",
        changedAt: "2026-12-01T02:00:00.000Z",
        record: {
          id: "iv-1",
          category: "Real Estate",
          principalAmount: 415000,
          currentValue: 512000,
          currency: "GBP",
        },
      }),
    ).toEqual({ amount: 512000, currency: "GBP" });
    expect(
      financeHistoryValue("investments", {
        sheet: "investments",
        recordId: "iv-2",
        revision: 1,
        action: "updated",
        changedAt: "2026-12-08T02:00:00.000Z",
        record: {
          id: "iv-2",
          category: "ETF",
          principalAmount: 42000,
          unit: 310,
          ticker: "US:VOO",
          currency: "USD",
        },
      }),
    ).toEqual({
      amount: 42000,
      currency: "USD",
      note: "Live price is not stored",
    });
    expect(
      financeHistoryValue("investments", {
        sheet: "investments",
        recordId: "iv-3",
        revision: 1,
        action: "updated",
        changedAt: "2026-12-08T02:00:00.000Z",
        record: {
          id: "iv-3",
          category: "Crypto",
          principalAmount: 61000,
          unit: 0.85,
          cryptoCurrency: "BTC",
          currency: "USD",
        },
      }),
    ).toEqual({
      amount: 51850,
      currency: "USD",
      note: "Live price is not stored",
    });
  });

  it("shows the monthly amount for a yearly income or expense and names the yearly figure", () => {
    expect(
      financeHistoryValue("expenses", {
        sheet: "expenses",
        recordId: "ex-3",
        revision: 1,
        action: "updated",
        changedAt: "2026-12-05T02:00:00.000Z",
        record: { id: "ex-3", amount: 28800, amountPeriod: "year", currency: "HKD" },
      }),
    ).toEqual({
      amount: 2400,
      currency: "HKD",
      note: "Yearly HK$ 28,800.00",
    });
  });

  it("reads the sheet amount field for the other versioned lists", () => {
    expect(
      financeHistoryValue("allocations", {
        sheet: "allocations",
        recordId: "ex-4",
        revision: 1,
        action: "updated",
        changedAt: "2026-12-01T02:00:00.000Z",
        record: { expenseId: "ex-4", accumulatedAmount: 41250, currency: "HKD" },
      }),
    ).toEqual({ amount: 41250, currency: "HKD" });
  });
});

describe("financeHistoryChange", () => {
  it("names a rename that left the value unchanged", () => {
    expect(
      financeHistoryChange({
        sheet: "accounts",
        recordId: "ac-1",
        revision: 2,
        action: "updated",
        changedAt: "2026-12-09T02:00:00.000Z",
        record: { id: "ac-1", description: "HSBC renamed", recordedValue: 128430.5, currency: "HKD" },
        previous: { id: "ac-1", description: "HSBC HK current", recordedValue: 128430.5, currency: "HKD" },
      }),
    ).toBe("Description");
  });

  it("labels the opening snapshot, a create, and a delete", () => {
    expect(financeHistoryChange(accountVersion("ac-1", 120000, "2026-11-01T02:00:00.000Z", "baseline"))).toBe(
      "Snapshot when history started",
    );
    expect(financeHistoryChange(accountVersion("ac-4", 640, "2026-12-02T02:00:00.000Z", "created"))).toBe("Created");
    expect(
      financeHistoryChange({
        sheet: "accounts",
        recordId: "ac-2",
        revision: 3,
        action: "deleted",
        changedAt: "2026-12-10T02:00:00.000Z",
        previous: { id: "ac-2", recordedValue: 1, currency: "GBP" },
      }),
    ).toBe("Deleted");
  });
});

describe("financeHistoryDate", () => {
  it("uses the UTC calendar day so it matches Last update", () => {
    expect(financeHistoryDate("2026-12-08T18:30:00.000Z")).toBe("December 8, 2026");
  });
});

describe("financeDeletedHistoryRecords", () => {
  it("lists a record whose latest version is a delete", () => {
    const deleted = financeDeletedHistoryRecords([
      accountVersion("ac-1", 120000, "2026-11-01T02:00:00.000Z", "baseline"),
      {
        sheet: "accounts",
        recordId: "ac-2",
        revision: 2,
        action: "deleted",
        changedAt: "2026-12-10T02:00:00.000Z",
        previous: { id: "ac-2", description: "Monzo", recordedValue: 3120.12, currency: "GBP" },
      },
    ]);
    expect(deleted).toEqual([{ recordId: "ac-2", title: "Monzo" }]);
  });
});
