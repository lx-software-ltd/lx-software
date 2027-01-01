import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../lib/apiAdminClient";
import type { HouseFinanceData } from "../lib/financeModel";
import { keys } from "../lib/queryKeys";
import { saveAllocationRecordsMutationOptions, saveHouseMutationOptions } from "./useFinance";
import type { FinanceAllocationRecord, FinancePersistedState } from "../lib/financeModel";
import { DEFAULT_FINANCE_STATE } from "../lib/financeModel";

vi.mock("../lib/apiAdminClient", () => ({
  adminFetchJson: vi.fn(),
}));

const house: HouseFinanceData = {
  defaultCurrency: "HKD",
  float: { amount: 0, currency: "HKD" },
  lines: [],
};

describe("saveHouseMutationOptions", () => {
  let qc: QueryClient;

  beforeEach(() => {
    vi.mocked(adminFetchJson).mockReset();
    qc = new QueryClient();
  });

  it("writes the saved house onto the finance query", () => {
    const { onSuccess } = saveHouseMutationOptions(qc);
    onSuccess({ house: "hillmarton", data: house }, { house: "hillmarton", data: house }, undefined);
    expect(qc.getQueryData(keys.finance)).toMatchObject({ hillmarton: house });
  });
});

describe("saveAllocationRecordsMutationOptions", () => {
  it("writes the next allocations before the save returns and restores them on failure", async () => {
    const qc = new QueryClient();
    const previous: FinanceAllocationRecord = {
      expenseId: "ex-4",
      description: "School fees",
      monthlyAmount: 13750,
      accumulatedAmount: 41250,
      currency: "HKD",
    };
    const next = { ...previous, accumulatedAmount: 55000 };
    qc.setQueryData<FinancePersistedState>(keys.finance, {
      ...DEFAULT_FINANCE_STATE,
      allocationRecords: [previous],
    });
    const options = saveAllocationRecordsMutationOptions(qc);
    const context = await options.onMutate?.([next]);
    expect(qc.getQueryData<FinancePersistedState>(keys.finance)?.allocationRecords[0]?.accumulatedAmount).toBe(
      55000,
    );
    options.onError?.(new Error("save failed"), [next], context);
    expect(qc.getQueryData<FinancePersistedState>(keys.finance)?.allocationRecords[0]?.accumulatedAmount).toBe(
      41250,
    );
  });
});
