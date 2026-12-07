import { describe, expect, it } from "vitest";
import {
  incompleteRejectBullet,
  mirroredSyncIsPending,
  mirroredSyncTimedOut,
  type MirroredBookSummary,
} from "./mirroredBook";

const empty: MirroredBookSummary = {
  configured: true,
  syncedAt: null,
  lastAttemptAt: null,
  pendingSince: null,
  syncError: null,
  outstandingByCurrency: {},
  openInvoices: 0,
  submittedExpenses: 0,
  paidExpenses: 0,
  skippedUnsupportedCurrency: 0,
  skippedIncomplete: 0,
};

describe("incompleteRejectBullet", () => {
  it("names the record and every missing field", () => {
    expect(
      incompleteRejectBullet({
        kind: "invoice",
        id: "inv-undated",
        label: "INV-1 Example Family",
        missing: ["currency", "date"],
        countedTwice: true,
      }),
    ).toBe(
      "Invoice INV-1 Example Family (inv-undated): missing a currency and a date. Counted again in the outstanding total because it is unpaid and has no currency.",
    );
    expect(
      incompleteRejectBullet({
        kind: "expense",
        id: "exp-blank",
        label: "Example Vendor INV-9",
        missing: ["amount"],
      }),
    ).toBe("Expense Example Vendor INV-9 (exp-blank): missing an amount.");
    expect(
      incompleteRejectBullet({ kind: "refund", id: "ref-open", label: "ref-open", missing: ["date"] }),
    ).toBe("Refund ref-open: missing a date.");
  });
});

describe("mirroredSyncIsPending", () => {
  it("is false when nothing is in flight", () => {
    expect(mirroredSyncIsPending(undefined)).toBe(false);
    expect(mirroredSyncIsPending(empty)).toBe(false);
  });

  it("is true while pendingSince is set", () => {
    expect(mirroredSyncIsPending({ ...empty, pendingSince: "2026-10-02T03:00:00.000Z" })).toBe(true);
  });
});

describe("mirroredSyncTimedOut", () => {
  it("is false until two minutes have passed", () => {
    const pendingSince = "2026-10-02T03:00:00.000Z";
    const start = Date.parse(pendingSince);
    expect(mirroredSyncTimedOut({ ...empty, pendingSince }, start + 119_000)).toBe(false);
    expect(mirroredSyncTimedOut({ ...empty, pendingSince }, start + 120_000)).toBe(true);
    expect(mirroredSyncTimedOut(empty, start + 120_000)).toBe(false);
  });
});
