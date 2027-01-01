import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../lib/apiAdminClient";
import type { FinanceAllocationRecord } from "../lib/financeModel";
import { FinanceAllocationsPanel } from "./FinanceAllocationsPanel";

vi.mock("../lib/apiAdminClient", () => ({
  adminFetchJson: vi.fn(),
  getAdminApiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "Load failed",
}));

const records: FinanceAllocationRecord[] = [
  {
    expenseId: "ex-4",
    description: "School fees",
    monthlyAmount: 13750,
    accumulatedAmount: 41250,
    currency: "HKD",
  },
  {
    expenseId: "__custom__income-1",
    description: "Salary buffer",
    monthlyAmount: 0,
    accumulatedAmount: 14042,
    currency: "HKD",
    isCustomAllocation: true,
    isIncome: true,
    allocationIncomeMonthly: 7021,
  },
  {
    expenseId: "__custom__pot-1",
    description: "Trip fund",
    monthlyAmount: 0,
    accumulatedAmount: 22000,
    currency: "HKD",
    isCustomAllocation: true,
  },
];

function renderPanel(
  onPatch: (patch: (prev: readonly FinanceAllocationRecord[]) => FinanceAllocationRecord[]) => void,
): ReturnType<typeof render> {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const tree: ReactElement = (
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <FinanceAllocationsPanel records={records} onPatch={onPatch} />
      </QueryClientProvider>
    </MemoryRouter>
  );
  return render(tree);
}

async function openRowMenu(description: string): Promise<HTMLElement> {
  const user = userEvent.setup();
  const row = screen.getByText(description).closest("tbody");
  if (!row) throw new Error(`missing row ${description}`);
  await user.click(row.querySelector(".admin-kebab") as HTMLButtonElement);
  return row;
}

describe("FinanceAllocationsPanel monthly actions", () => {
  beforeEach(() => {
    vi.mocked(adminFetchJson).mockReset();
    vi.mocked(adminFetchJson).mockResolvedValue({ items: [] });
    HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
      this.open = false;
    };
  });

  it("adds the monthly amount on an expense row", async () => {
    const onPatch = vi.fn();
    renderPanel(onPatch);
    const row = await openRowMenu("School fees");
    expect(within(row).getByRole("button", { name: "Add expenses", hidden: true })).toBeTruthy();
    expect(within(row).queryByRole("button", { name: "Remove income", hidden: true })).toBeNull();
    await userEvent.setup().click(within(row).getByRole("button", { name: "Add expenses", hidden: true }));
    expect(onPatch).not.toHaveBeenCalled();
    await userEvent.setup().click(screen.getByRole("button", { name: "Add expenses" }));
    expect(onPatch).toHaveBeenCalledTimes(1);
    const patch = onPatch.mock.calls[0][0] as (
      prev: readonly FinanceAllocationRecord[],
    ) => FinanceAllocationRecord[];
    expect(patch(records)[0].accumulatedAmount).toBe(55000);
  });

  it("subtracts the monthly amount on an income row", async () => {
    const onPatch = vi.fn();
    renderPanel(onPatch);
    const row = await openRowMenu("Salary buffer");
    expect(within(row).getByRole("button", { name: "Remove income", hidden: true })).toBeTruthy();
    expect(within(row).queryByRole("button", { name: "Add expenses", hidden: true })).toBeNull();
    await userEvent.setup().click(within(row).getByRole("button", { name: "Remove income", hidden: true }));
    await userEvent.setup().click(screen.getByRole("button", { name: "Remove income" }));
    const patch = onPatch.mock.calls[0][0] as (
      prev: readonly FinanceAllocationRecord[],
    ) => FinanceAllocationRecord[];
    expect(patch(records)[1].accumulatedAmount).toBe(7021);
  });

  it("omits the monthly action on a custom pot", async () => {
    renderPanel(vi.fn());
    const row = await openRowMenu("Trip fund");
    expect(within(row).queryByRole("button", { name: "Add expenses", hidden: true })).toBeNull();
    expect(within(row).queryByRole("button", { name: "Remove income", hidden: true })).toBeNull();
    expect(within(row).getByRole("button", { name: "Edit custom allocation", hidden: true })).toBeTruthy();
  });

  it("asks before discarding unsaved editor changes", async () => {
    const onPatch = vi.fn();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter initialEntries={["/?allocation=ex-4"]}>
        <QueryClientProvider client={client}>
          <FinanceAllocationsPanel records={records} onPatch={onPatch} />
        </QueryClientProvider>
      </MemoryRouter>,
    );
    const input = document.querySelector("#alloc-linked-accum") as HTMLInputElement;
    await userEvent.setup().clear(input);
    await userEvent.setup().type(input, "999");
    const row = await openRowMenu("School fees");
    await userEvent.setup().click(within(row).getByRole("button", { name: "Add expenses", hidden: true }));
    expect(screen.getByRole("heading", { name: "Discard unsaved edits?" })).toBeTruthy();
    expect(onPatch).not.toHaveBeenCalled();
    expect(document.querySelector("#alloc-linked-accum")).toBeTruthy();
  });

  it("shows Income on a linked row tagged Income", () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={client}>
          <FinanceAllocationsPanel
            records={[{ ...records[0], isIncome: true }]}
            onPatch={vi.fn()}
          />
        </QueryClientProvider>
      </MemoryRouter>,
    );
    const row = screen.getByText("School fees").closest("tbody");
    expect(row?.querySelector('td[data-column="tags"]')?.textContent).toBe("Expenses, Income");
  });

  it("disables the monthly action while a save is in flight", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={client}>
          <FinanceAllocationsPanel records={records} onPatch={vi.fn()} isSaving />
        </QueryClientProvider>
      </MemoryRouter>,
    );
    const row = await openRowMenu("School fees");
    expect(within(row).getByRole("button", { name: "Add expenses", hidden: true })).toHaveProperty(
      "disabled",
      true,
    );
    expect(
      within(row).getByRole("button", { name: "Edit accumulated amount", hidden: true }),
    ).toHaveProperty("disabled", true);
  });

  it("undoes the monthly amount from the kebab", async () => {
    function Harness() {
      const [rows, setRows] = useState(records);
      return (
        <FinanceAllocationsPanel
          records={rows}
          onPatch={(patch) => setRows((prev) => patch(prev))}
        />
      );
    }
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={client}>
          <Harness />
        </QueryClientProvider>
      </MemoryRouter>,
    );
    const row = await openRowMenu("School fees");
    await userEvent.setup().click(within(row).getByRole("button", { name: "Add expenses", hidden: true }));
    await userEvent.setup().click(screen.getByRole("button", { name: "Add expenses" }));
    expect(row.querySelector('td[data-column="accum"]')?.textContent).toBe("HK$ 55,000.00");
    expect(row.querySelector('td[data-column="tags"]')?.textContent).toBe("Expenses, Applied this month");
    const again = await openRowMenu("School fees");
    await userEvent.setup().click(within(again).getByRole("button", { name: "Undo monthly amount", hidden: true }));
    expect(again.querySelector('td[data-column="accum"]')?.textContent).toBe("HK$ 41,250.00");
  });
});
