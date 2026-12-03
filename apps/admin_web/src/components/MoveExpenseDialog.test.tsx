import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../lib/apiAdminClient";
import { lxSoftwareBookFixture } from "../lib/mock/fixtures";
import { keys } from "../lib/queryKeys";
import type { HouseFinanceData, HouseStatementLine } from "../lib/financeModel";
import { HouseStatementPanel } from "./HouseStatementPanel";

vi.mock("../lib/apiAdminClient", async () => {
  const actual = await vi.importActual<typeof import("../lib/apiAdminClient")>("../lib/apiAdminClient");
  return { ...actual, adminFetchJson: vi.fn() };
});

const fetchJson = vi.mocked(adminFetchJson);

function Harness() {
  const book = useQuery({
    queryKey: keys.book("lxSoftware"),
    queryFn: async () => lxSoftwareBookFixture,
    initialData: lxSoftwareBookFixture,
    staleTime: Infinity,
  });
  if (!book.data) return null;
  return (
    <HouseStatementPanel
      houseKey="lxSoftware"
      data={book.data}
      onPatch={vi.fn()}
      lockedLineType="expenditure"
    />
  );
}

function renderHarness(): ReturnType<typeof render> {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  client.setQueryData(keys.book("lxSoftware"), lxSoftwareBookFixture);
  client.setQueryData<HouseFinanceData>(keys.book("findingAlpha"), {
    defaultCurrency: "HKD",
    float: { amount: 0, currency: "HKD" },
    lines: [],
  });
  const tree: ReactElement = (
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <Harness />
      </QueryClientProvider>
    </MemoryRouter>
  );
  return render(tree);
}

describe("Move expense", () => {
  beforeEach(() => {
    fetchJson.mockReset();
    HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
      this.open = false;
    };
  });

  it("moves the line off LX Software and onto Finding Alpha", async () => {
    const line = lxSoftwareBookFixture.lines.find((item) => item.id === "lx-2") as HouseStatementLine;
    fetchJson.mockResolvedValue({ from: "lxSoftware", to: "findingAlpha", line });
    renderHarness();

    fireEvent.click(screen.getByRole("button", { name: "Move to…", hidden: true }));
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "findingAlpha" } });
    fireEvent.click(screen.getByRole("button", { name: "Move" }));

    await waitFor(() => {
      expect(fetchJson).toHaveBeenCalledWith("/v1/admin/finance/move-expense", {
        method: "POST",
        body: JSON.stringify({ from: "lxSoftware", to: "findingAlpha", lineId: "lx-2" }),
      });
    });
    expect(screen.queryByText("Company secretary annual fee")).toBeNull();
  });
});
