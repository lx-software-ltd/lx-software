import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../lib/apiAdminClient";
import { MirroredBookSummaryCard } from "./MirroredBookSummaryCard";

vi.mock("../lib/apiAdminClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/apiAdminClient")>();
  return { ...actual, adminFetchJson: vi.fn() };
});

const base = {
  configured: true,
  syncedAt: "2026-12-07T00:00:00.000Z",
  lastAttemptAt: "2026-12-07T00:00:00.000Z",
  pendingSince: null,
  syncError: null,
  outstandingByCurrency: { HKD: 1 },
  openInvoices: 1,
  submittedExpenses: 0,
  paidExpenses: 0,
  skippedUnsupportedCurrency: 0,
  skippedIncomplete: 0,
};

function renderCard() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MirroredBookSummaryCard bookKey="evolveSprouts" />
    </QueryClientProvider>,
  );
}

describe("MirroredBookSummaryCard incomplete rows", () => {
  beforeEach(() => {
    vi.mocked(adminFetchJson).mockReset();
  });

  it("keeps the sentence collapsed until it is opened", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({
      ...base,
      skippedIncomplete: 2,
      skippedIncompleteRows: [
        { kind: "invoice", id: "inv-undated", label: "INV-1 Example Family", missing: ["date"] },
        { kind: "expense", id: "exp-blank", label: "exp-blank", missing: ["amount", "currency"] },
      ],
    });
    const user = userEvent.setup();
    renderCard();
    const summary = await screen.findByText(/were missing an amount, currency, or date/);
    const details = summary.closest("details");
    expect(details?.open).toBe(false);
    await user.click(summary);
    expect(details?.open).toBe(true);
    expect(screen.getByText("Invoice INV-1 Example Family (inv-undated): missing a date.")).toBeTruthy();
    expect(screen.getByText("Expense exp-blank: missing an amount and a currency.")).toBeTruthy();
  });

  it("asks for a sync when the count has no rows yet", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({ ...base, skippedIncomplete: 26 });
    renderCard();
    expect(await screen.findByText(/The last sync stored only the count/)).toBeTruthy();
  });

  it("hides the sentence when nothing was skipped", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue(base);
    renderCard();
    expect(await screen.findByText("1")).toBeTruthy();
    expect(screen.queryByText(/were missing an amount/)).toBeNull();
  });
});
