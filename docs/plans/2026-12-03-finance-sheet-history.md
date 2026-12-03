# Plan: Keep every version of a House Finance sheet row

**Status**: Implemented
**Zone**: red overall. The read routes are new API Gateway routes. Steps before that are yellow. Approved in chat on 3 December 2026, with the four questions answered: both read routes, version the allocation percentages, leave statement lines for later, and no console screen.

## Goal

For income, expenses, investments, savings, pension, accounts, liabilities and allocations:

- A changed row is stored as a new immutable version. Older versions are never edited.
- A deleted row leaves the current sheet and stays in the history.
- `GET /v1/admin/finance/history` and `GET /v1/partner/finance/history` return the versions.

## Design

`FINANCE#sheet#<slug>` / `STATE` stays the current sheet and gains `rev`. One version item per row change:

- `pk=FINHIST#<sheet>`, `sk=<rev 10 digits>#<recordId>`
- `gsi1pk=FINHIST#<sheet>#<recordId>`, `gsi1sk=<rev>`
- `action` is `baseline`, `created`, `updated` or `deleted`
- `record` is the row after the change, `previous` is the row before it
- `actor` is `user:<sub>` or `system:bank-sync`

`recordId` is `id`, and `expenseId` on allocations. The expenses allocation percentages are the row `__allocation-percents__`. Rows do not set `expiresAt`.

`save_finance_sheet` diffs the stored rows against the incoming rows, ignoring `lastUpdated` and treating `100` and `100.0` as the same. No difference rewrites `STATE` at the same `rev` and writes no versions. A difference is one `TransactWriteItems` call: the `STATE` put, conditioned on `rev`, and one put per version, conditioned on the item not existing. More than 99 changed rows use consecutive transactions; a conflict after an earlier chunk answers 409 and says part of the save was stored. A lost revision answers 409 without retrying the caller's sheet. A transient transaction conflict retries up to three times. Bank sync rebuilds the balance merge from the rows just read. Duplicate record ids are rejected. See `2026-12-03-finance-history-review-fixes.md`.

The first real change of a sheet that has no `rev` writes a `baseline` row at revision 0 for each stored row, then the change at revision 1. If versions exist but `rev` does not (a rollback), the gap between the replay and `STATE` is recorded with `source: resync` before the new save.

The read takes `sheet` (required), `record_id`, `after_revision`, `since`, `until`, `order`, `limit` (max 200) and `cursor`. `changes` is computed while reading an `updated` row. The partner route is GET-only under the existing `finance` scope.

## Files

- `backend/lambda/admin/finance_history.py`, `finance_history_api.py`, `finance_routes.py` (new). The sheet PUT handlers move out of `dispatch.py` because that file is at its length ceiling. The read API is a second module so each file stays under 500 lines.
- `backend/lambda/admin/bank_sync.py`: the accounts rewrite goes through the same save. A lost race is an error on the sync result.
- `backend/lambda/admin/dispatch.py`, `board_public_api.py`: the two GET routes, and `FINHIST#` stays out of `/records`.
- `backend/infrastructure/lib/admin-api-routes.ts` and `docs/api/*.yaml`: the routes. The deployed stage is already the full contract, so they ship with this change. `admin-api-live-routes.ts` stays as the historical table.
- `docs/deployment/admin-website.md`, `docs/architecture/overview.md`, `docs/architecture/security.md`.

## Non-goals

House statement lines, statement books, a console history screen, and a restore route. A deleted row comes back by saving it again with the same id.

## Invariants this change preserves

`GET /finance` and the PUT response bodies stay the same. Finance stays GET-only for API keys. `write_blocked` and `contracts/**` stay untouched.

## Done when

`python3 -m unittest discover -p 'test_*.py' -v` in `backend/lambda/admin`. `npm test` in `apps/admin_web`. `npm test` and `npm run build` in `backend/infrastructure`. `python3 scripts/check_openapi_routes.py` and `python3 scripts/check-contracts.py`. The file-length, PII, test-focus and agent-rules hooks.

## Rollback

Revert the Lambda. Saves become plain puts again and the version rows stay, unread. A later deploy uses the `resync` rule. The routes can stay; without the handler they answer 404.
