# Plan: Name the Evolve Sprouts rows the mirror skipped

**Status**: Implemented
**Zone**: yellow

## Goal

The Evolve Sprouts summary sentence "N payments, expenses, or invoices were missing an amount, currency, or date" opens a collapsed list. Each bullet names one rejected row (kind, label, id, and every missing field) so the row can be found in the Evolve Sprouts database.

## Non-goals

- Listing currencies the admin does not keep. That stays a separate sentence.
- Querying Aurora on page load. The list is written during sync, with the rest of the snapshot.
- Changing which rows are skipped, or the numeric `skippedIncomplete` total.

## Files

- `backend/lambda/admin/evolvesprouts_finance_rejects.py` — classify a row and cap the stored list
- `backend/lambda/admin/evolvesprouts_finance.py` — collect rejects while building lines; store them on the mirror snapshot
- `backend/lambda/admin/test_evolvesprouts_finance.py` — the existing mirror fixture names the rejects
- `backend/lambda/admin/test_evolvesprouts_finance_rejects.py` — classifier and the 200-row cap
- `apps/admin_web/src/lib/mirroredBook.ts` — summary type and bullet text
- `apps/admin_web/src/components/MirroredBookSummaryCard.tsx` — `AdminDisclosure` and the bullet list
- `apps/admin_web/src/lib/mock/routes/context.ts` — fixture rows so the mock console can open the list
- `docs/deployment/admin-website.md` — the snapshot now keeps the row list

## Invariants this change preserves

- Issued invoices, succeeded refunds, and submitted or paid expenses are still the only rows considered. Draft, voided, and amended expenses stay out.
- A zero or negative total counts as a missing amount. A refund with no positive amount is still omitted and not counted.
- An issued unpaid invoice with a blank currency is still counted twice: once as a skipped gain, and once in the outstanding total. The bullet says so. The number on the sentence does not change.
- Codes outside GBP, HKD, USD, EUR, CNY, SGD, and AED stay on the other sentence.
- Page load still reads the last snapshot and does not query Aurora.
- A snapshot from before this change has a count and no rows. The disclosure says to sync now.

## Done when

`python3 -m unittest test_evolvesprouts_finance test_evolvesprouts_finance_rejects` in `backend/lambda/admin`. `npm run test:unit` and `npm run lint` in `apps/admin_web`. The mock Evolve Sprouts dashboard opens the disclosure and shows one bullet per sample row. `python3 -m ruff check` on the touched Python. File-length, test-focus, and PII hooks on the touched files.

## Rollback

Revert the commit. Older admin pages ignore `skippedIncompleteRows`. A new page treats a missing list as empty and asks for a sync.

## Open questions

None.
