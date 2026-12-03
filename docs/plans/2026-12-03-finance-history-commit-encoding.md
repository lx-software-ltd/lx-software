# Plan: Send House Finance sheet saves to DynamoDB once encoded

**Status**: Implemented
**Zone**: yellow

## Goal

Every House Finance save that records a change answered 500 in production. `PUT /v1/admin/finance/allocations` at 2026-12-03 04:50:57 UTC failed with `TransactionCanceledException` `[ValidationError, None]`.

`_commit_dynamo` encoded each item with `TypeSerializer` and sent it through `table.meta.client`. That client belongs to the boto3 resource, which encodes Python values again. `pk` reached DynamoDB as `{"M": {"S": {"S": ...}}}`, so the key was not a string.

Pass plain Python values to the resource client so it encodes them once. The test drives a real boto3 resource and checks the request body DynamoDB would receive.

## Non-goals

- Changing conflict handling, chunking, or the history read API.
- Mapping other DynamoDB validation errors to a 4xx.

## Files

- `backend/lambda/admin/finance_history_commit.py`
- `backend/lambda/admin/test_finance_history_fixes.py`

## Invariants this change preserves

- The sheet put keeps `attribute_not_exists(rev)` or `rev = :rev`. Version puts keep `attribute_not_exists(pk)`.
- Floats are still converted to `Decimal` by `_to_ddb_nested` before the call.
- A failed save has no effect on the sheet. Baseline rows written before the failure are reused by the resync path on the next save.

## Done when

- The commit test sees `{"S": "FINANCE#sheet#income"}` for `pk`, `{"N": "1"}` for `rev`, and `{"N": "100.5"}` for an amount in the request body.
- `python3 -m unittest discover -p 'test_*.py'` in `backend/lambda/admin` passes.
- `scripts/ci/mypy.sh`, `ruff`, and the pre-commit checks pass.

## Rollback

Revert the commit. Sheet saves that change a row answer 500 again.

## Open questions

None.
