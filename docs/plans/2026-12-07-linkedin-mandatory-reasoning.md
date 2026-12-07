# Plan: LinkedIn drafts on models that require reasoning

**Status**: Implemented
**Zone**: yellow

## Goal

Sunday's weekly draft run failed in one OpenRouter 400: "Reasoning is mandatory for this endpoint and cannot be disabled." Draft calls always send `reasoning: {enabled: false, exclude: true}`. That stays the right call when the model allows it, because a short JSON post does not benefit from chain-of-thought and a thinking model can spend the whole token budget before the JSON.

When the catalogue says reasoning is mandatory, or the request is rejected with that 400, call the model at its lowest supported effort, leave the trace out of the reply, and raise the token allowance so the JSON still fits.

## Non-goals

- Executive Board meetings, reviews, and other model calls.
- Changing the stack default model.
- Raising the 2000 / 4000 token budget for models that can turn reasoning off.

## Files

- `backend/lambda/admin/linkedin_reasoning.py` — catalogue read, effort choice, and the one retry
- `backend/lambda/admin/linkedin_draft.py` — use that policy for the draft and the picture brief
- `backend/lambda/admin/test_linkedin_reasoning.py` — policy and the 400 recovery
- `backend/lambda/admin/test_linkedin.py` — keep the existing draft tests off the network
- `docs/deployment/admin-website.md` — the draft reasoning sentence
- `scripts/file-length-allowlist.txt` — lower `linkedin_draft.py` after the move

## Invariants this change preserves

- A model that can turn reasoning off still gets `enabled: false` and `exclude: true`, including a model whose default is to think.
- Those calls still use 2000 tokens, then 4000 after a length cut-off.
- A 400 that is not the mandatory-reasoning refusal is not retried.
- A catalogue failure does not fail the batch. The call starts with reasoning off and still recovers from that 400.
- JSON mode, temperature 0.9, the `linkedin` key, `owner: draft`, and `data_collection: deny` stay.
- A length cut-off still retries once, then stops the batch with an error that names the model.
- Voice, reach rules, and the company-name block are unchanged.

## Done when

- A mandatory model is called once, at its lowest effort (`minimal`, otherwise `low`, otherwise the next listed effort), with `exclude: true`, 6000 tokens, and 8000 after a length cut-off.
- `effort: none` is never sent to a mandatory model.
- The OpenRouter 400 "Reasoning is mandatory" retries once at low effort and at least 6000 tokens, and the next call in the process skips the 400.
- A different 400 is not retried.
- A catalogue error leaves reasoning off and is not fetched again for that process.
- `python3 -m unittest test_linkedin_reasoning test_linkedin` in `backend/lambda/admin` passes.
- `ruff check` on the touched Python, and `check-file-length`, `check-test-focus`, `check-pii`, and `validate-agent-rules` on the touched files.

## Rollback

Revert the commit. Every draft sends reasoning disabled again, and a mandatory model fails the batch with the 400.

## Open questions

None.
