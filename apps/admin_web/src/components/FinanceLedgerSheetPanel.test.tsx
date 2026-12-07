import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { financeFixture } from "../lib/mock/fixtures";
import { LEDGER_RELATED_HOUSE_OPTIONS } from "../lib/houses";
import {
  EXPENSE_CATEGORIES,
  EXPENSE_LEDGER_FLAG_FIELDS,
  INCOME_CATEGORIES,
  INCOME_LEDGER_FLAG_FIELDS,
} from "../lib/financeModel";
import { FinanceLedgerSheetPanel } from "./FinanceLedgerSheetPanel";

function renderSheet(
  sheet: "income" | "expenses",
): ReturnType<typeof render> {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const shared = {
    onPatch: vi.fn(),
    isSaving: false,
    relatedHouseOptions: LEDGER_RELATED_HOUSE_OPTIONS,
  };
  const tree: ReactElement = (
    <MemoryRouter>
      <QueryClientProvider client={client}>
        {sheet === "income" ? (
          <FinanceLedgerSheetPanel
            {...shared}
            sheetId="income"
            categories={INCOME_CATEGORIES}
            records={financeFixture.incomeRecords}
            formSectionTitle="Income record"
            tableSectionTitle="Monthly Income"
            deleteConfirmMessage="Delete this income record?"
            emptyMessage="No income records yet."
            incomeFlagFields={INCOME_LEDGER_FLAG_FIELDS}
            allocationRecordsForSyntheticIncome={financeFixture.allocationRecords}
          />
        ) : (
          <FinanceLedgerSheetPanel
            {...shared}
            sheetId="expenses"
            categories={EXPENSE_CATEGORIES}
            records={financeFixture.expenseRecords}
            formSectionTitle="Expense record"
            tableSectionTitle="Monthly Expenses"
            deleteConfirmMessage="Delete this expense record?"
            emptyMessage="No expense records yet."
            alphabetizeCategoryDropdown
            expenseFlagFields={EXPENSE_LEDGER_FLAG_FIELDS}
          />
        )}
      </QueryClientProvider>
    </MemoryRouter>
  );
  return render(tree);
}

function totalNoteCell(tableLabel: string): HTMLElement {
  const table = screen.getByRole("region", { name: tableLabel });
  const note = table.querySelector(".admin-table-total-note");
  const cell = note?.closest("td");
  if (!cell) throw new Error(`missing total note in ${tableLabel}`);
  return cell;
}

describe("FinanceLedgerSheetPanel total row", () => {
  it("puts the Total and Frankfurter note in Category on Income", () => {
    renderSheet("income");

    const cell = totalNoteCell("Monthly Income");
    expect(cell.getAttribute("data-column")).toBe("cat");
    expect(cell.textContent).toMatch(/Total/);
    expect(cell.querySelector(".admin-table-total-note")).toBeTruthy();

    const table = screen.getByRole("region", { name: "Monthly Income" });
    const descriptionTotal = within(table).getAllByRole("cell").find(
      (candidate) =>
        candidate.getAttribute("data-column") === "desc" &&
        candidate.closest("tr")?.classList.contains("table-secondary"),
    );
    expect(descriptionTotal).toBeTruthy();
    expect(descriptionTotal?.textContent?.trim()).toBe("");

    expect(screen.getByRole("columnheader", { name: /Category/ }).className).not.toContain(
      "admin-col-secondary",
    );
    expect(screen.getByRole("columnheader", { name: /Description/ }).className).toContain(
      "admin-col-secondary",
    );

    const salary = within(table).getAllByRole("cell", { name: /Salary/ })[0];
    expect(salary.getAttribute("data-column")).toBe("cat");
    expect(salary.textContent).toContain("LX Software salary");
  });

  it("puts the Total and Frankfurter note in Category on Expenses", () => {
    renderSheet("expenses");

    const cell = totalNoteCell("Monthly Expenses");
    expect(cell.getAttribute("data-column")).toBe("cat");
    expect(cell.textContent).toMatch(/Total/);

    const mortgage = screen.getAllByRole("cell", { name: /Mortgage/ })[0];
    expect(mortgage.getAttribute("data-column")).toBe("cat");
    expect(mortgage.textContent).toContain("Hillmarton mortgage");
  });
});
