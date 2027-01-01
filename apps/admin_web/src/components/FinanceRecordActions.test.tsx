import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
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

const versions = [
  {
    sheet: "accounts",
    recordId: "ac-1",
    revision: 2,
    action: "updated",
    changedAt: "2026-12-09T02:00:00.000Z",
    actor: "user:admin",
    source: "admin",
    record: { id: "ac-1", description: "HSBC HK current", recordedValue: 128430.5, currency: "HKD" },
    previous: { id: "ac-1", description: "HSBC HK current", recordedValue: 120000, currency: "HKD" },
  },
  {
    sheet: "accounts",
    recordId: "ac-1",
    revision: 1,
    action: "baseline",
    changedAt: "2026-12-01T02:00:00.000Z",
    actor: "user:admin",
    source: "admin",
    record: { id: "ac-1", description: "HSBC HK current", recordedValue: 120000, currency: "HKD" },
  },
];

describe("FinanceRecordActions", () => {
  beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
      this.open = false;
      this.dispatchEvent(new Event("close"));
    };
    vi.mocked(adminFetchJson).mockReset();
  });

  it("adds Show history only after the record lookup finds a real change", async () => {
    vi.mocked(adminFetchJson).mockImplementation(async (path: string) => {
      if (path.includes("recordId=ac-1")) {
        return { sheet: "accounts", revision: 2, items: versions };
      }
      if (path.includes("recordId=ac-2")) {
        return {
          sheet: "accounts",
          revision: 2,
          items: [
            {
              sheet: "accounts",
              recordId: "ac-2",
              revision: 1,
              action: "baseline",
              changedAt: "2026-12-01T02:00:00.000Z",
              record: { id: "ac-2", recordedValue: 3120.12, currency: "GBP" },
            },
          ],
        };
      }
      throw new Error(`unexpected ${path}`);
    });

    const user = userEvent.setup();
    const withHistory = renderActions("ac-1");
    expect(adminFetchJson).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "More actions" }));
    expect(await screen.findByRole("button", { name: "Show history", hidden: true })).toBeTruthy();
    expect(vi.mocked(adminFetchJson).mock.calls.every(([path]) => String(path).includes("recordId=ac-1"))).toBe(
      true,
    );
    await user.click(screen.getByRole("button", { name: "Show history", hidden: true }));
    expect(await screen.findByRole("dialog", { name: "History" })).toBeTruthy();
    expect(screen.getByText("HSBC HK current")).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Date" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Change" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Historical value" })).toBeTruthy();
    expect(screen.getByText("HK$ 128,430.50")).toBeTruthy();
    expect(screen.getByText("Value")).toBeTruthy();
    expect(screen.getByText("Snapshot when history started")).toBeTruthy();
    expect(screen.getByText("December 9, 2026")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "History" })).toBeNull();
    });
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "More actions" }));
    withHistory.unmount();

    renderActions("ac-2");
    await user.click(screen.getByRole("button", { name: "More actions" }));
    await waitFor(() => {
      expect(adminFetchJson).toHaveBeenCalled();
    });
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Show history", hidden: true })).toBeNull();
    });
    expect(screen.getByRole("button", { name: "Edit record", hidden: true })).toBeTruthy();
  });

  it("places an extra action between Edit and Show history", async () => {
    const user = userEvent.setup();
    const onExtra = vi.fn();
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={client}>
        <FinanceRecordActions
          sheet="accounts"
          recordId="ac-2"
          title="HSBC HK current"
          onEdit={() => undefined}
          onDelete={() => undefined}
          extraActions={[
            {
              id: "add-expenses",
              label: "Add expenses",
              iconClassName: "bi bi-plus-circle",
              onClick: onExtra,
            },
          ]}
        />
      </QueryClientProvider>,
    );
    await user.click(screen.getByRole("button", { name: "More actions" }));
    const labels = screen.getAllByRole("button", { hidden: true }).map((button) => button.textContent);
    expect(labels.indexOf("Edit record")).toBeLessThan(labels.indexOf("Add expenses"));
    await user.click(screen.getByRole("button", { name: "Add expenses", hidden: true }));
    expect(onExtra).toHaveBeenCalledTimes(1);
  });

  it("shows the lookup error instead of hiding history", async () => {
    vi.mocked(adminFetchJson).mockRejectedValue(new Error("History unavailable"));
    const user = userEvent.setup();
    renderActions("ac-1");
    await user.click(screen.getByRole("button", { name: "More actions" }));
    expect(await screen.findByRole("button", { name: "Show history", hidden: true })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Show history", hidden: true }));
    expect(await screen.findByRole("alert")).toHaveTextContent("History unavailable");
  });
});
