import type { HouseFinanceData } from "../financeModel";

const isoDaysAgo = (days: number): string =>
  new Date(Date.now() - days * 86_400_000).toISOString();

export const findingAlphaBookFixture: HouseFinanceData = {
  defaultCurrency: "HKD",
  float: { amount: 0, currency: "HKD" },
  lines: [
    {
      id: "fa-1",
      dateUtc: isoDaysAgo(4),
      type: "income",
      description: "Paper fill — sample account",
      netAmount: 240,
      vat: 0,
      currency: "HKD",
      grossAmount: 240,
    },
    {
      id: "fa-2",
      dateUtc: isoDaysAgo(11),
      type: "expenditure",
      description: "Market data — sample vendor",
      netAmount: 80,
      vat: 0,
      currency: "USD",
      grossAmount: 80,
    },
  ],
};
