# Plan: Move an expense across projects

**Status**: Implemented
**Zone**: red (`contracts/finance.json`, `backend/infrastructure` routes), approved in chat on 3 December 2026. The Lambda and admin console edits are yellow.

## Goal

Move an expenditure line from one editable statement book to another. The books are LX Software, Siu Tin Dei, and Finding Alpha. Finding Alpha becomes a statement book so a line has somewhere to land. Evolve Sprouts stays on its product-database ledger.

## Non-goals

- Gains, House Finance rows, and Evolve Sprouts lines stay where they are.
- No new inbound mailbox, AWS catalog row, or OpenRouter payer change.
- The Executive Board still totals only the Siu Tin Dei book.
- Statement books still have no revision history. A save that races the move can overwrite a book, the same way a statement-book PUT does today. The move itself writes both books in one transaction.

## Files

- `contracts/finance.json`: add `findingAlpha`. Leave it out of `mirroredStatementBooks`. Sync generated copies.
- `backend/infrastructure/lib/admin-api-routes.ts`: `GET`/`PUT /v1/admin/finding-alpha`, the two parse-statement routes, and `POST /v1/admin/finance/move-expense`. These are net-new gateway routes.
- `backend/lambda/admin/statement_book_move.py`: the transaction.
- `backend/lambda/admin/statement_book_http.py`: the existing book handler, moved out of `dispatch.py` so that file stays under its ceiling.
- Admin page, nav, mock, and the Expenses **Move to…** action.

## Invariants this change preserves

- Evolve Sprouts PUT and statement import stay 403.
- Partner finance stays GET-only. The move route is admin JWT only.
- A moved line keeps its id, amounts, currency, and attachments.
- A failed transaction leaves the line on the source book.

## Done when

- `python3 scripts/sync-contracts.py` and `python3 scripts/check-contracts.py`
- `python3 -m unittest test_statement_book_move.py test_siu_tin_dei.py -v` in `backend/lambda/admin`
- `npm test` in `backend/infrastructure`
- `npm run test:unit` in `apps/admin_web`
- `npm run dev:mock`, then move an LX Software expense to Finding Alpha in the browser

## Rollback

Remove `findingAlpha` from the contract and the gateway routes, and drop the move route. Lines already stored on `FINANCE#book#findingAlpha` stay in the table until a later edit.

## Open questions

None.
