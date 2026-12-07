# Plan: LinkedIn reasoning review fixes

**Status**: Implemented
**Zone**: yellow

## Goal

Close the ten gaps in the mandatory-reasoning draft path. Read one model row instead of the whole catalogue. Refresh a success after ten minutes and a failure after one minute, and let one in-flight read serve concurrent callers. Keep the answer budget near the ordinary 2000 / 4000 by adding 1000 tokens of headroom, not a tripled ceiling. Share one timeout across the disabled attempt, the low-effort retry, and one adjustment if the provider rejects `exclude` or the effort. Forget a learned rejection when that row expires. Describe the current behaviour in the reasoning-tokens seed.

## Non-goals

- A billed completion against OpenRouter. This environment has no API key. The request uses the published fields (`effort`, `exclude`, `enabled`), and a 400 that names `exclude` or the effort is adjusted once.
- Executive Board model calls.
- Changing the 2000 / 4000 budget for models that can turn reasoning off.

## Files

- `backend/lambda/admin/linkedin_reasoning.py`
- `backend/lambda/admin/linkedin_draft.py` — drop the token re-exports and the unused initial budget
- `backend/lambda/admin/test_linkedin_reasoning.py`
- `backend/lambda/admin/test_linkedin.py` — read the budgets from `linkedin_reasoning`
- `backend/lambda/admin/linkedin_seeds.py` — the reasoning-tokens seed
- `docs/deployment/admin-website.md`
- `scripts/file-length-allowlist.txt` — lower `linkedin_draft.py`

## Invariants this change preserves

- A model that can turn reasoning off still gets `enabled: false` and `exclude: true` at 2000 tokens, then 4000 after a length cut-off.
- A 400 that is not a reasoning refusal is not retried.
- JSON mode, temperature 0.9, the `linkedin` key, `owner: draft`, and `data_collection: deny` stay.
- A length cut-off still retries once, then stops the batch with an error that names the model.
- `effort: none` is never sent.

## Done when

- `GET /api/v1/model/{author}/{slug}` is the only catalogue read. A slug that is not `author/name` is not fetched.
- Two callers of the same slug share one read. A failure is read again after 60 seconds. A success expires after 600 seconds, and so does a learned rejection.
- A mandatory call uses 3000 tokens, then 5000. Both are below a tripled ordinary budget.
- The disabled attempt and its retries share the caller's timeout via `wall_clock_seconds`.
- A 400 that names `exclude` is retried without it. A 400 that names the effort steps to the next larger effort once. A model row with no effort list sends `low`, which the catalogue treats as allowed.
- `python3 -m unittest test_linkedin_reasoning test_linkedin` in `backend/lambda/admin` passes.
- `ruff check` and the file-length, test-focus, PII, and agent-rules hooks pass on the touched files.

## Rollback

Revert the commit. Drafts go back to the previous mandatory path: full catalogue, 6000 / 8000 tokens, and a learned rejection kept until the process exits.

## Open questions

None.
