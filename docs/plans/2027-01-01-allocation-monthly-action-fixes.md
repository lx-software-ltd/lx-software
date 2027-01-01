# Plan: Fix the Allocations monthly-action review findings

**Status**: Implemented
**Zone**: yellow

## Goal

Make **Add expenses** and **Remove income** safe to use on House Finance Allocations:

- A dirty editor asks before the action discards those edits.
- The action asks for confirmation, can be undone from the kebab, and marks the UTC month it was applied.
- **Remove income** stops at zero.
- A linked row tagged Income shows that tag.
- An allocations save writes the new list into the finance cache before the PUT returns, and rolls the cache back if the save fails. Row edits stay disabled while a save is in flight.
- Twelve monthly steps of a yearly amount recover the yearly total.
- Mock mode drops a stored allocation whose expense is no longer allocated, matching the live API. Fixture custom ids stay.
- The plan, the component notes, and the tests cover the behaviour. The allocations panel wiring is readable and the file stays within its line allowance.

## Non-goals

A bulk apply, a change to Income or Expenses ledger rows, and a new shared contract. The allocations PUT gains one optional field, `monthlyAppliedMonth`, stored with the row.

## Files

- `apps/admin_web/src/lib/finance/allocations.ts`, `types.ts`, `normalize.ts`
- `apps/admin_web/src/components/FinanceAllocationsPanel.tsx` and a row-actions helper so the panel does not grow
- `apps/admin_web/src/hooks/useFinance.ts`
- `apps/admin_web/src/lib/mock/allocationRecords.ts`
- `backend/lambda/admin/finance_store.py`
- Tests beside those files
- `apps/admin_web/docs/UI_COMPONENTS.md`
- `docs/plans/2027-01-01-allocation-monthly-actions.md`

## Invariants this change preserves

Every row action stays in the kebab. Linked description, monthly amount, and currency stay read-only. Custom pots still have no monthly action. Deletes and dirty-row switches use `ConfirmDialog`.

## Done when

`npm run test:unit`, `npm run lint`, and `npm run typecheck` in `apps/admin_web`. The allocations cases in `backend/lambda/admin` `python3 -m unittest`. `npm run dev:mock`, then confirm, apply, undo, the Income tag, the dirty-editor prompt, and the phone layout. `pre-commit run check-file-length --all-files`.

## Rollback

Revert the commit. Rows saved with `monthlyAppliedMonth` keep that field; older readers ignore it.

## Open questions

None. The applied month is the UTC calendar month, matching allocation `lastUpdated`.
