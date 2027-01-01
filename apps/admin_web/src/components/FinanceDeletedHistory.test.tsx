import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../lib/apiAdminClient";
import { FinanceDeletedHistory } from "./FinanceDeletedHistory";

vi.mock("../lib/apiAdminClient", () => ({
  adminFetchJson: vi.fn(),
  getAdminApiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "Load failed",
}));

describe("FinanceDeletedHistory", () => {
  beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
      this.open = false;
    };
    vi.mocked(adminFetchJson).mockReset();
  });

  it("loads deleted records only when asked, then opens that history", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({
      sheet: "accounts",
      revision: 3,
      items: [
        {
          sheet: "accounts",
          recordId: "ac-2",
          revision: 3,
          action: "deleted",
          changedAt: "2026-12-10T02:00:00.000Z",
          previous: { id: "ac-2", description: "Monzo", recordedValue: 3120.12, currency: "GBP" },
        },
      ],
    });
    const user = userEvent.setup();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <FinanceDeletedHistory sheet="accounts" />
      </QueryClientProvider>,
    );
    expect(adminFetchJson).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Deleted records" }));
    expect(await screen.findByRole("button", { name: "Show history for Monzo" })).toBeTruthy();
    expect(String(vi.mocked(adminFetchJson).mock.calls[0]?.[0])).not.toContain("recordId=");
    await user.click(screen.getByRole("button", { name: "Show history for Monzo" }));
    expect(await screen.findByRole("dialog", { name: "History" })).toBeTruthy();
    expect(screen.getByText("Deleted")).toBeTruthy();
    expect(screen.getByText("£ 3,120.12")).toBeTruthy();
  });
});
