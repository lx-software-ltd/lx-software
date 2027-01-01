# Plan: Apply monthly amounts from the Allocations kebab

**Status**: Implemented
**Zone**: yellow

## Goal

On House Finance **Allocations**, each income or expense row gets a kebab action that updates the accumulated amount by one monthly amount:

- Income rows (`isIncome`): **Remove income** sets accumulated to accumulated − monthly income.
- Expense rows (linked Allocate expenses that are not income): **Add expenses** sets accumulated to accumulated + monthly amount.

Custom rows with no income tag, and rows whose monthly amount is not positive, keep the current menu. The save uses the existing allocations PUT, so `lastUpdated` and history follow the same path as an accumulated-amount edit.

## Non-goals

A bulk “apply this month” control, changing Income or Expenses ledger rows, and any Lambda or contract change. The mock rebuild is only so `dev:mock` matches the live allocations PUT response.

## Files

- `apps/admin_web/src/lib/finance/allocations.ts` and `lib/financeModel.test.ts`
- `apps/admin_web/src/components/FinanceRecordActions.tsx` and its test
- `apps/admin_web/src/components/FinanceAllocationsPanel.tsx` (allow-listed; must not grow)
- `apps/admin_web/src/components/FinanceAllocationsPanel.test.tsx`
- Mock allocations PUT rebuilds the same full rows as the live API, so a save keeps description and monthly amount

## Invariants this change preserves

Every row action stays in the kebab. Linked expense description, monthly amount, and currency stay read-only. Custom non-income rows still have no monthly amount. The allocations PUT body is unchanged except for the new accumulated amount.

## Done when

`npm run test:unit` and `npm run lint` in `apps/admin_web`. `npm run dev:mock`, then on Allocations apply **Add expenses** on School fees and **Remove income** on a custom income row, and confirm the accumulated amounts. `pre-commit run check-file-length --all-files`.

## Rollback

Revert the SPA commit. Stored accumulated amounts stay at the last saved values.

## Open questions

None. A linked row tagged Income uses **Remove income**, because that monthly amount is income.
