# Plan: Chair replies may be a JSON array

**Status**: Implemented
**Zone**: yellow

A stand-up on `qwen/qwen4-max` failed in the agenda step with "Model response payload is not an object". That text is raised only when the reply is valid JSON and not an object. Positions already accept an array. The agenda, the challenge and the minutes still use the strict object reader.

## Goal

Let the agenda and the challenge accept a top-level JSON array of objects. Ask once when the minutes are not an object, then fail the meeting if the second reply is still not an object. Keep the bad reply in that second request.

## Non-goals

- Changing `parse_json_object_text`. Other callers still require an object.
- A second model, a timeout change, or a Settings write.
- Retrying a reply that parses but has no usable agenda items.

## Files

- `backend/lambda/admin/board_meeting_json.py` — new. Read a phase reply, wrap an array, ask once.
- `backend/lambda/admin/board_meeting.py` — agenda, challenge and synthesis call it. The file must not grow.
- `backend/lambda/admin/board_budget.py` — a thinking JSON call keeps an array. It was wiped because it does not start with `{`.
- `backend/lambda/admin/test_board.py` — an array agenda, an array challenge, a minutes retry, and a minutes failure.
- `docs/architecture/executive-board.md` — the three reply shapes.

## Invariants this change preserves

- `parse_json_object_text` still rejects a top-level array.
- One slow member still does not fail a stand-up. A chair reply that cannot be read does.
- The retry is inside the meeting phase, not on an HTTP request.
- An agenda of objects in `{"items": [...]}` is unchanged.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board.TestMeetings test_board.TestNormalizers` in `backend/lambda/admin`.

`python3 -m ruff check` on the touched Python. `pre-commit run check-file-length`, `check-pii`, `check-test-focus` and `validate-agent-rules` on the touched files.

## Rollback

Revert the commit. The agenda, challenge and minutes use the strict object reader again.

## Open questions

None.
