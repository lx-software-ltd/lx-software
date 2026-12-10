# Plan: Chair replies may be a JSON array

**Status**: Implemented
**Zone**: yellow

A stand-up on `qwen/qwen4-max` failed in the agenda step with "Model response payload is not an object". That text is raised only when the reply is valid JSON and not an object. Positions already accept an array. The agenda, the challenge and the minutes still use the strict object reader.

## Goal

Let the agenda and the challenge accept a top-level JSON array of objects. Ask once when the minutes are not an object, then fail the meeting if the second reply is still not an object. Keep the bad reply in that second request.

## Non-goals

- Changing `parse_json_object_text`. Other callers still require an object.
- A second model, or a Settings write. The follow-up below does change how the chair retry spends the phase timeout.
- Retrying a reply that parses but has no usable agenda items. The follow-up below lifts this.

## Files

- `backend/lambda/admin/board_meeting_json.py` — new. Read a phase reply, wrap an array, ask once.
- `backend/lambda/admin/board_meeting.py` — agenda, challenge and synthesis call it. The file must not grow.
- `backend/lambda/admin/board_budget.py` — a thinking JSON call keeps an array. It was wiped because it does not start with `{`.
- `backend/lambda/admin/test_board.py` — an array agenda, an array challenge, a minutes retry, and a minutes failure.
- `backend/lambda/admin/test_board_meeting_json.py` — a misnamed list, a blank agenda, the shared timeout, and the error text.
- `docs/architecture/executive-board.md` — the three reply shapes.

## Invariants this change preserves

- `parse_json_object_text` still rejects a top-level array.
- One slow member still does not fail a stand-up. A chair reply that cannot be read does.
- The retry is inside the meeting phase, not on an HTTP request.
- An agenda of objects in `{"items": [...]}` is unchanged.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_meeting_json test_board.TestMeetings test_board.TestNormalizers test_board_reasoning` in `backend/lambda/admin`.

`python3 -m ruff check` on the touched Python. `pre-commit run check-file-length`, `check-pii`, `check-test-focus` and `validate-agent-rules` on the touched files.

## Rollback

Revert the commit. The agenda, challenge and minutes use the strict object reader again.

## Follow-up: a reply that parses can still be unusable

The first change accepts any object, and any array of objects. A review of that change found four gaps, plus three smaller ones.

- An object whose list sits under another name (`agenda` instead of `items`, `disagreements` instead of `conflicts`) is not asked again. When that object has exactly one usable list, read it under the expected name. When it has two, ask once.
- The retry shape uses empty strings. A model that copies it produces items with no title and no question, and the meeting fails. Describe the fields instead, and tell the model not to copy the descriptions.
- The retry is a second call with the full 100-second phase timeout, so one chair step can take 200 seconds. The two calls share that 100 seconds. The second call gets only the time still left. With under a second left, do not call again.
- A failed retry always says "not an object", and the meeting row does not keep the reply. Name what came back (empty, prose, a JSON array, a blank agenda, more than one list) and keep a short extract of the reply on the meeting error.
- An empty agenda array is treated as a successful reply and then fails with no retry. Ask once. An empty conflict list stays valid: the chair may find no disagreement.
- A thinking call keeps any text that starts with `[`, so a trace is parsed and then retried. Keep a JSON object or array, including one that follows a preface. Drop a `[` trace that is not JSON.
- Cover a preface before an array, a misnamed list, a blank agenda, prose that stays prose, and the shared timeout.

## Non-goals of the follow-up

- Changing `parse_json_object_text`.
- A second model, or a Settings write.
- Storing the full reply. The meeting error keeps a short extract.
- Making an empty conflict list fail the deep dive.

## Open questions

None.
