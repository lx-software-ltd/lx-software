# Plan: Ledger total in the Category column

**Status**: Implemented
**Zone**: yellow

## Goal

On House Finance Income and Expenses, put the Total label and the Frankfurter note in the Category column. Category stays visible at every width so that footer does not sit in a hidden column. Description becomes the secondary column, and its text stays on phones in the Category meta line.

## Non-goals

Other House Finance tabs (accounts, investments, allocations, liabilities, savings, pension). No change to how the total is calculated or which currency it uses.

## Files

- `apps/admin_web/src/components/FinanceLedgerSheetPanel.tsx` — footer cell, column priority, phone meta
- `apps/admin_web/src/components/FinanceLedgerSheetPanel.test.tsx` — footer column and phone meta

## Invariants this change preserves

The FX note and display-currency picker render once. Phones still show one identifying column plus the kebab, with description, tags, amount, and related property repeated in the meta line. Accounts, investments, and the other finance tables keep their own footer columns.

## Done when

- The ledger panel test shows Total and the Frankfurter note in the Category cell on Income and Expenses
- `npm run test:unit` and `npm run lint` in `apps/admin_web` pass
- `npm run dev:mock`: Income and Expenses show the block under Category on desktop, and the total remains on a phone-width viewport

## Rollback

Revert the change.

## Open questions

None.
