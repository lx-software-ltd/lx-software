# Plan: Keep zero-total Evolve Sprouts invoices

**Status**: Implemented
**Zone**: yellow

## Goal

An issued Evolve Sprouts invoice whose total is 0 is a gain on the mirrored book. It is not an incomplete row.

## Non-goals

- Treating a zero or negative expense as a book line. An expense total of 0 stays incomplete.
- Treating a zero refund as a book line. A refund with no positive amount stays omitted and is not counted.
- Changing outstanding invoices, unsupported currencies, or the disclosure UI.

## Files

- `backend/lambda/admin/evolvesprouts_finance.py` — invoice totals of 0 produce amounts
- `backend/lambda/admin/test_evolvesprouts_finance.py` — a zero invoice is a line; a negative invoice and a zero expense stay incomplete
- `docs/deployment/admin-website.md` — say that a zero invoice total is a gain

## Invariants this change preserves

- A missing, non-numeric, or negative invoice total is still incomplete.
- Currency and date are still required. An unsupported currency stays on the other count.
- Draft, voided, and amended expenses stay out.
- An unpaid issued invoice with no currency is still counted twice.
- Page load still reads the last snapshot and does not query Aurora.

## Done when

`python3 -m unittest test_evolvesprouts_finance test_evolvesprouts_finance_rejects` in `backend/lambda/admin`. `python3 -m ruff check` and `python3 -m mypy --ignore-missing-imports` on `evolvesprouts_finance.py`. `evolvesprouts_finance.py` stays at or under 500 lines.

## Rollback

Revert the commit. The next sync classifies zero-total invoices as incomplete again.

## Open questions

None.
