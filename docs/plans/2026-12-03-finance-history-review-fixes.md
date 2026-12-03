# Plan: Fix the House Finance history review findings

**Status**: Implemented
**Zone**: yellow. The partner history throttle is one line in `backend/infrastructure/lib/admin-api-routes.ts` (red). It is in scope because the review asked for that paging limit to be fixed.

## Goal

Make the sheet history from `2026-12-03-finance-sheet-history.md` match the review:

1. An admin save that loses the revision check answers 409 and does not write the caller's stale sheet. A transient transaction conflict still retries. Bank sync rebuilds the balance merge from the rows just read and retries that.
2. Only `ConditionalCheckFailed` and `TransactionConflict` become that 409. Other cancelled transactions raise the DynamoDB error.
3. A conflict after an earlier chunk of a large save answers 409 and says part of the save was stored.
4. A duplicate record id is rejected.
5. A failed bank sync marks the accounts it tried to update as errors.
6. A no-op save of a sheet that already has versions sets `rev`, so later saves do not reread the whole history.
7. A cursor for another sheet or record is rejected. The start key sent to DynamoDB contains only the keys that query uses.
8. A page that already holds the last matching version has no `nextCursor`.
9. Docs say a baseline or resync version carries the actor and time of the save that recorded it.
10. The reported `revision`, and a whole-sheet version query, use a consistent read. A `record_id` query stays on the index.
11. A unit test covers the production transaction builder.
12. Each chunk applies the rows once. The partner history route allows 10 requests per second so paging is usable. Other partner reads stay at 2.

## Non-goals

A console history screen, a restore route, statement lines, and raising the throttle on any route other than `GET /v1/partner/finance/history`.

## Files

- `backend/lambda/admin/finance_history.py`, `finance_history_commit.py`, `finance_history_api.py`, `finance_routes.py`, `bank_sync.py`
- `backend/lambda/admin/test_finance_history.py`, `test_finance_history_fixes.py`, `test_bank_sync.py`, `test_support.py`
- `backend/infrastructure/lib/admin-api-routes.ts` and its route-stage test
- `docs/architecture/overview.md`, `docs/architecture/security.md`, `docs/deployment/admin-website.md`, `docs/api/admin.yaml`, `docs/api/partner.yaml`

## Invariants this change preserves

`GET /finance` and successful PUT bodies stay the same. Finance stays GET-only for API keys. `write_blocked` and `contracts/**` stay untouched. A version row is still never updated.

## Done when

`python3 -m unittest discover -p 'test_*.py'` in `backend/lambda/admin`. `npm test` and `npm run build` in `backend/infrastructure`. `python3 scripts/check_openapi_routes.py`. The file-length, PII, test-focus, and agent-rules hooks, plus ruff.

## Rollback

Revert the commit. Saves go back to the previous history writer. Version rows already stored stay.

## Open questions

None.
