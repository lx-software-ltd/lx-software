import { describe, expect, it } from "vitest";
import type { FinanceAllocationRecord } from "./types";
import {
  allocationMonthlyActionKind,
  allocationTagsCellLabel,
  applyAllocationMonthlyAction,
} from "./allocations";

const expense: FinanceAllocationRecord = {
  expenseId: "ex-4",
  description: "School fees",
  monthlyAmount: 13750,
  accumulatedAmount: 41250,
  currency: "HKD",
};

const income: FinanceAllocationRecord = {
  expenseId: "__custom__income-1",
  description: "Salary buffer",
  monthlyAmount: 0,
  accumulatedAmount: 14042,
  currency: "HKD",
  isCustomAllocation: true,
  isIncome: true,
  allocationIncomeMonthly: 7021,
};

const customPot: FinanceAllocationRecord = {
  expenseId: "__custom__pot-1",
  description: "Trip fund",
  monthlyAmount: 0,
  accumulatedAmount: 22000,
  currency: "HKD",
  isCustomAllocation: true,
};

describe("allocationMonthlyActionKind", () => {
  it("uses Remove income for a tagged income row with a positive monthly amount", () => {
    expect(allocationMonthlyActionKind(income)).toBe("remove-income");
    expect(
      allocationMonthlyActionKind({
        ...expense,
        isIncome: true,
      }),
    ).toBe("remove-income");
  });

  it("uses Add expenses for a linked expense row that is not income", () => {
    expect(allocationMonthlyActionKind(expense)).toBe("add-expenses");
  });

  it("hides the action on custom pots, pension-only rows, and non-positive monthly amounts", () => {
    expect(allocationMonthlyActionKind(customPot)).toBeNull();
    expect(
      allocationMonthlyActionKind({
        ...customPot,
        isPension: true,
      }),
    ).toBeNull();
    expect(
      allocationMonthlyActionKind({
        ...expense,
        monthlyAmount: 0,
      }),
    ).toBeNull();
    expect(
      allocationMonthlyActionKind({
        ...income,
        allocationIncomeMonthly: 0,
      }),
    ).toBeNull();
  });
});

describe("allocationTagsCellLabel", () => {
  it("shows Income on a linked row tagged Income", () => {
    expect(allocationTagsCellLabel({ ...expense, isIncome: true })).toBe("Expenses, Income");
  });
});

describe("applyAllocationMonthlyAction", () => {
  it("subtracts monthly income from the accumulated amount", () => {
    const next = applyAllocationMonthlyAction([income, expense], income.expenseId);
    expect(next[0].accumulatedAmount).toBe(7021);
    expect(next[1]).toEqual(expense);
  });

  it("adds the monthly expense to the accumulated amount", () => {
    const next = applyAllocationMonthlyAction([income, expense], expense.expenseId);
    expect(next[1].accumulatedAmount).toBe(55000);
    expect(next[0]).toEqual(income);
  });

  it("rounds money to cents and leaves rows without an action unchanged", () => {
    const tax: FinanceAllocationRecord = {
      ...expense,
      expenseId: "ex-tax",
      monthlyAmount: 16027.2,
      accumulatedAmount: 168135.9,
    };
    expect(applyAllocationMonthlyAction([tax], tax.expenseId)[0].accumulatedAmount).toBe(184163.1);
    expect(applyAllocationMonthlyAction([customPot], customPot.expenseId)[0]).toEqual(customPot);
  });

  it("recovers a yearly amount after twelve monthly steps", () => {
    let rows: FinanceAllocationRecord[] = [
      { ...expense, monthlyAmount: 100 / 12, accumulatedAmount: 0 },
    ];
    for (let step = 1; step <= 12; step += 1) {
      const month = `2026-${String(step).padStart(2, "0")}`;
      rows = applyAllocationMonthlyAction(rows, expense.expenseId, month);
    }
    expect(rows[0].accumulatedAmount).toBe(100);
  });

  it("does not take income below zero", () => {
    const low: FinanceAllocationRecord = { ...income, accumulatedAmount: 7000 };
    expect(allocationMonthlyActionKind(low)).toBeNull();
    expect(applyAllocationMonthlyAction([low], low.expenseId)[0].accumulatedAmount).toBe(7000);
  });

  it("marks the UTC month and hides the action until the next month", () => {
    const applied = applyAllocationMonthlyAction([expense], expense.expenseId, "2027-01");
    expect(applied[0].monthlyAppliedMonth).toBe("2027-01");
    expect(allocationMonthlyActionKind(applied[0], "2027-01")).toBeNull();
    expect(allocationMonthlyActionKind(applied[0], "2027-02")).toBe("add-expenses");
  });
});
