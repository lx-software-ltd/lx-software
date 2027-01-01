# Plan: Show House Finance record history from the row menu

**Status**: Implemented
**Zone**: yellow

## Goal

On the eight House Finance sheets that already keep versions (income, expenses, investments, savings, pension, accounts, liabilities, allocations):

- A row whose id appears in `GET /v1/admin/finance/history` gets **Show history** in the same kebab as Edit and Delete.
- Choosing it opens a dialog of that record's versions, newest first, with the change date and the historical value.
- A row with no stored versions keeps the current menu.

House statement lines stay as they are. They are not versioned.

## Non-goals

Restore, a whole-sheet history screen, statement books, and any change to the history write path or API Gateway routes.

## Files

- `apps/admin_web/src/lib/financeHistory.ts`, `hooks/useFinanceHistory.ts`, `components/FinanceRecordActions.tsx`, `components/FinanceHistoryDialog.tsx`
- The eight finance list panels, `hooks/useFinance.ts`, `lib/queryKeys.ts`
- Mock history fixtures and `GET /v1/admin/finance/history`
- `docs/architecture/overview.md`, `apps/admin_web/docs/UI_COMPONENTS.md`

Allow-listed panels may not grow. Each kebab becomes one `FinanceRecordActions` call so those files stay at or under their listed length.

## Invariants this change preserves

`GET /finance` and sheet PUTs stay the same. History remains read-only. Every row action stays in the kebab. House tabs keep their current menus.

## Done when

`npm run test:unit` and `npm run lint` in `apps/admin_web`. `npm run dev:mock`, then open Accounts, confirm Show history only on rows with versions, and read date plus historical value. `pre-commit run check-file-length --all-files`.

## Rollback

Revert the SPA commit. Version rows stay unread by the console.

## Open questions

None.
