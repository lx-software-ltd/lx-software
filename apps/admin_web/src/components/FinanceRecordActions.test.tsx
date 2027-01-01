import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../lib/apiAdminClient";
import { FinanceRecordActions } from "./FinanceRecordActions";

vi.mock("../lib/apiAdminClient", () => ({
  adminFetchJson: vi.fn(),
  getAdminApiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "Load failed",
}));

function renderActions(recordId: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <FinanceRecordActions
        sheet="accounts"
        recordId={recordId}
        title="HSBC HK current"
        onEdit={() => undefined}
        onDelete={() => undefined}
      />
    </QueryClientProvider>,
  );
}

describe("FinanceRecordActions", () => {
  beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
      this.open = false;
    };
  });

  it("adds Show history only when the record has stored versions", async () => {
    vi.mocked(adminFetchJson).mockImplementation(async (path: string) => {
      if (path.startsWith("/v1/admin/finance/history") && !path.includes("recordId=")) {
        return {
          sheet: "accounts",
          revision: 2,
          items: [
            {
              sheet: "accounts",
              recordId: "ac-1",
              revision: 1,
              action: "updated",
              changedAt: "2026-12-09T02:00:00.000Z",
              actor: "user:admin",
              source: "admin",
              record: { id: "ac-1", recordedValue: 128430.5, currency: "HKD" },
            },
          ],
        };
      }
      if (path.includes("recordId=ac-1")) {
        return {
          sheet: "accounts",
          revision: 2,
          items: [
            {
              sheet: "accounts",
              recordId: "ac-1",
              revision: 2,
              action: "updated",
              changedAt: "2026-12-09T02:00:00.000Z",
              actor: "user:admin",
              source: "admin",
              record: { id: "ac-1", recordedValue: 128430.5, currency: "HKD" },
            },
            {
              sheet: "accounts",
              recordId: "ac-1",
              revision: 1,
              action: "baseline",
              changedAt: "2026-12-01T02:00:00.000Z",
              actor: "user:admin",
              source: "admin",
              record: { id: "ac-1", recordedValue: 120000, currency: "HKD" },
            },
          ],
        };
      }
      throw new Error(`unexpected ${path}`);
    });

    const user = userEvent.setup();
    const withHistory = renderActions("ac-1");
    expect(await screen.findByRole("button", { name: "Show history", hidden: true })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Show history", hidden: true }));
    expect(await screen.findByRole("dialog", { name: "History" })).toBeTruthy();
    expect(screen.getByText("HSBC HK current")).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Date" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Historical value" })).toBeTruthy();
    expect(screen.getByText("HK$ 128,430.50")).toBeTruthy();
    expect(screen.getByText("HK$ 120,000.00")).toBeTruthy();
    withHistory.unmount();

    renderActions("ac-2");
    expect(screen.queryByRole("button", { name: "Show history", hidden: true })).toBeNull();
    expect(screen.getByRole("button", { name: "Edit record", hidden: true })).toBeTruthy();
  });
});
