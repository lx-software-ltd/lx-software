import type { FinanceHistoryItem } from "../financeHistory";

function version(
  sheet: string,
  recordId: string,
  revision: number,
  action: string,
  changedAt: string,
  record: Record<string, unknown>,
  previous?: Record<string, unknown>,
): FinanceHistoryItem {
  return {
    sheet,
    recordId,
    revision,
    action,
    changedAt,
    actor: "user:mock-admin",
    source: "admin",
    record,
    ...(previous ? { previous } : {}),
  };
}

/** Seed versions so mock Accounts and the other finance sheets can show history. */
export const financeHistoryFixture: readonly FinanceHistoryItem[] = [
  version("accounts", "ac-1", 0, "baseline", "2026-11-01T02:00:00.000Z", {
    id: "ac-1",
    description: "HSBC HK current",
    accountType: "Bank Account",
    recordedValue: 120000,
    currency: "HKD",
  }),
  version(
    "accounts",
    "ac-1",
    1,
    "updated",
    "2026-12-09T02:00:00.000Z",
    {
      id: "ac-1",
      description: "HSBC HK current",
      accountType: "Bank Account",
      recordedValue: 128430.5,
      currency: "HKD",
    },
    {
      id: "ac-1",
      description: "HSBC HK current",
      accountType: "Bank Account",
      recordedValue: 120000,
      currency: "HKD",
    },
  ),
  version("accounts", "ac-3", 0, "baseline", "2026-09-01T02:00:00.000Z", {
    id: "ac-3",
    description: "Amex Platinum",
    accountType: "Credit Card",
    recordedValue: 16400,
    lastStatementAmount: 15100,
    currency: "HKD",
  }),
  version(
    "accounts",
    "ac-3",
    2,
    "updated",
    "2026-12-03T02:00:00.000Z",
    {
      id: "ac-3",
      description: "Amex Platinum",
      accountType: "Credit Card",
      recordedValue: 18250,
      lastStatementAmount: 16400,
      currency: "HKD",
    },
    {
      id: "ac-3",
      description: "Amex Platinum",
      accountType: "Credit Card",
      recordedValue: 16400,
      lastStatementAmount: 15100,
      currency: "HKD",
    },
  ),
  version("investments", "iv-2", 1, "updated", "2026-12-08T02:00:00.000Z", {
    id: "iv-2",
    category: "ETF",
    principalAmount: 42000,
    unit: 310,
    ticker: "US:VOO",
    currency: "USD",
  }),
  version("investments", "iv-3", 1, "updated", "2026-12-08T02:00:00.000Z", {
    id: "iv-3",
    category: "Crypto",
    principalAmount: 61000,
    unit: 0.85,
    cryptoCurrency: "BTC",
    currency: "USD",
  }),
  version(
    "expenses",
    "ex-3",
    1,
    "updated",
    "2026-12-05T02:00:00.000Z",
    {
      id: "ex-3",
      description: "Family health cover",
      amount: 28800,
      amountPeriod: "year",
      currency: "HKD",
    },
    {
      id: "ex-3",
      description: "Family health cover",
      amount: 24000,
      amountPeriod: "year",
      currency: "HKD",
    },
  ),
  version("savings", "sv-1", 1, "updated", "2026-12-04T02:00:00.000Z", {
    id: "sv-1",
    value: 180000,
    currency: "HKD",
  }),
  version("pension", "pn-1", 1, "updated", "2026-12-02T02:00:00.000Z", {
    id: "pn-1",
    value: 486000,
    currency: "HKD",
  }),
  version("income", "in-1", 1, "updated", "2026-12-01T02:00:00.000Z", {
    id: "in-1",
    amount: 62000,
    currency: "HKD",
  }),
  version("expenses", "ex-2", 1, "updated", "2026-12-05T02:00:00.000Z", {
    id: "ex-2",
    amount: 1450,
    currency: "HKD",
  }),
  version("liabilities", "li-2", 1, "updated", "2026-12-06T02:00:00.000Z", {
    id: "li-2",
    outstandingBalance: 96000,
    currency: "HKD",
  }),
  version("allocations", "ex-4", 1, "updated", "2026-12-07T02:00:00.000Z", {
    expenseId: "ex-4",
    accumulatedAmount: 41250,
    currency: "HKD",
  }),
];
