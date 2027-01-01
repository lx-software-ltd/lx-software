# Plan: Fix the House Finance history review findings

**Status**: Implemented
**Zone**: yellow

## Goal

Correct the Show history dialog and the kebab that opens it:

- Investment history shows the stored notional (units times the entered unit price, or real-estate current value). It does not invent a live market price. ETF and crypto rows say the live price is not stored.
- Income and expenses show the same monthly amount as the table. A yearly row also names the yearly amount that was entered.
- Each version says what changed, including a rename that left the value alone, and a baseline is labelled as the snapshot taken when history started.
- A row whose only version is that baseline does not get Show history.
- Closing the dialog with X returns focus to the kebab, the same way Esc does.
- The menu loads one record when it opens. The tab does not download the whole sheet. A failed lookup is visible. A lone baseline stays hidden after the lookup finishes.
- Reopening history after a save waits for the fresh read, and retries briefly so a lagging record index can catch up.
- History dates use the UTC calendar day, matching Last update.
- Deleted records stay reachable from a Deleted records control on the sheet.
- A Playwright test covers Show history.

## Non-goals

Restore, a change to the history write path, and a new API route. House statement tabs stay as they are.

## Files

- `apps/admin_web/src/lib/financeHistory.ts`, `hooks/useFinanceHistory.ts`, `components/FinanceRecordActions.tsx`, `components/FinanceHistoryDialog.tsx`, `components/FinanceDeletedHistory.tsx`
- `components/ui/AdminDialog.tsx`, `components/ui/AdminRowActions.tsx`
- `pages/FinancePage.tsx`, mock history fixture
- Tests, `e2e/finance-history.spec.ts`, `docs/architecture/overview.md`, `apps/admin_web/docs/UI_COMPONENTS.md`

## Invariants this change preserves

`GET /finance` and sheet PUTs stay the same. History stays read-only. Every row action stays in the kebab. Allow-listed panels do not grow. House tabs keep their current menus.

## Done when

`npm run test:unit`, `npm run lint`, and `npm run test:e2e` in `apps/admin_web`. `npm run dev:mock`: Accounts Show history, a rename, a yearly expense, an ETF row, X focus, and Deleted records.

## Rollback

Revert the SPA commit. Stored versions are unchanged.

## Open questions

None.
