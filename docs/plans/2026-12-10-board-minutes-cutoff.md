# Plan: A chair reply cut off at its token limit

**Status**: Implemented
**Zone**: yellow

A stand-up on `qwen/qwen4-max` failed at 22:51 HKT on 10 December with "Model response is not valid JSON". The logs show both minutes calls stopped at exactly 2200 completion tokens, the stand-up minutes limit. The model wrote indented JSON that did not fit. The retry kept the same limit and only said the JSON was invalid, so it was cut off again.

## Goal

When a chair reply is cut off at its limit (`finish_reason` `length`) and cannot be read, ask once with a 6000-token limit. The retry says the reply was cut off and asks for compact, shorter JSON. The meeting error says the reply was cut off. A minutes reply that is an array holding one object is read as that object.

## Non-goals

- Raising the first-call limits. A reply that fits keeps today's cost.
- Changing member positions, rebuttals or chat.
- A contract edit or a Settings write.

## Files

- `backend/lambda/admin/board_budget.py` — the 6000-token cut-off limit is public as `CUT_OFF_RETRY_TOKENS`.
- `backend/lambda/admin/board_meeting_json.py` — a cut-off reply is asked again at that limit. A one-object minutes array is unwrapped.
- `backend/lambda/admin/test_board_meeting_json.py` — the cut-off retry, its prompt, its error, and the unwrap.
- `backend/lambda/admin/test_board.py` — a stand-up whose minutes are cut off once still succeeds.
- `docs/architecture/executive-board.md` — the cut-off retry.

## Invariants this change preserves

- One retry per chair call, inside the 100-second phase timeout.
- A thinking call keeps its own cut-off retry. The chair retry does not lower its limit.
- A reply that fits uses the phase limit unchanged.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_meeting_json test_board.TestMeetings test_board_reasoning` in `backend/lambda/admin`. `ruff check` and `mypy --ignore-missing-imports` on the touched Python. The file-length, PII, test-focus and agent-rules hooks on the touched files.

## Rollback

Revert the commit. A cut-off chair reply is asked again at the same limit.

## Open questions

None.
