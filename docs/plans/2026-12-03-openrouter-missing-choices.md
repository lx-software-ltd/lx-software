# Plan: Report the provider error when OpenRouter returns no choices

**Status**: Implemented
**Zone**: yellow

## Goal

A staff step fails with `step error: OpenRouter response choices are missing` when OpenRouter has already accepted the request and then returns HTTP 200 with no completion. That body is either an `error` object (code, message, `metadata.error_type`) and a generation id, or `choices` null or empty with no envelope. `chat_completion` treats the parsed JSON as success, so the provider status never reaches the model walk, the provider-ignore retry, or the staff step.

Raise that body as `OpenRouterError` inside the model loop. Use `error.code` as `status` and keep the JSON on `body`. Missing, null, or empty `choices`, and a first choice that is not an object, are status 502. `finish_reason: error` is status 502 when the body has no error object. Partial text beside either failure is not returned.

A status 402 from that body, including a 402 beside partial text, reaches `_trip_openrouter_credits`. That trips the budget breaker, requeues the task, and `openrouter_credits_paused` holds the staff queue for 30 minutes.

## Non-goals

- Retrying the HTTP call again in `post_json`. OpenRouter has already failed over providers for that request.
- Changing which statuses walk to the next model, which statuses ignore a provider, or how a staff step retries.
- Streaming responses. Staff steps do not stream.

## Files

- `backend/lambda/admin/openrouter_message.py`
- `backend/lambda/admin/openrouter_completion.py`
- `backend/lambda/admin/openrouter_client.py`
- `backend/lambda/admin/test_openrouter_client.py`

## Invariants this change preserves

- A choice with empty content and no error object still returns blank text. A tool call with no error object is still returned.
- An error object or `finish_reason: error` is raised inside the model loop. The partial text is not the answer.
- A 402 in that body trips the budget breaker and pauses the staff queue for 30 minutes.
- The model walk still continues only for 429, 502, 503, and a wall-clock timeout.
- Provider ignore still runs only for 403 and 504.
- `OpenRouterError` and the text helpers live in `openrouter_message.py` and stay importable from `openrouter_client`. The client file shrinks and its allowlist entry is lowered.

## Done when

- A 200 rate-limit body with no choices raises status 429, names the generation, and walks to the next fallback.
- A 200 body with `choices: null` raises status 502 and walks.
- A 400 body does not walk. A 402 body keeps status 402 and does not walk.
- A 403 body with `provider_name` retries once with that provider ignored.
- Partial text beside an error object or `finish_reason: error` raises, and a 402 beside that text keeps status 402.
- A first choice that is not an object raises status 502 and walks.
- A tool call with no error object is returned.
- `python3 -m unittest test_openrouter_client` in `backend/lambda/admin` passes, then `python3 -m unittest discover -s backend/lambda/admin -p 'test_*.py'` from the repo root.
- `ruff` and `check-file-length` pass.

## Rollback

Revert the commit. Choiceless 200 bodies again fail as `OpenRouter response choices are missing` with no status, and a credit error inside a 200 is not parked.

## Open questions

None.
