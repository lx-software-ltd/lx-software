# Plan: Think on the deep-dive challenge and the minutes

**Status**: Done
**Zone**: yellow

## Goal

Let a deep dive think while it weighs the room, and keep every other board call on the existing rule: reasoning off when the model allows it.

The challenge and the deep-dive minutes pass `think=True`. The payload is `effort: low` with the trace excluded, because models such as `qwen/qwen4-max` accept an effort and have no token cap for the trace. The caller adds the existing 1000-token headroom once. A model that requires reasoning keeps its catalogue effort and does not get a second 1000. A reply cut off at the ceiling is retried once at 6000 tokens inside the same deadline, and both calls are billed. A 400 retries with reasoning off only when the provider says reasoning is unsupported. A prose trace is dropped only on these JSON calls. The shared reply reader is unchanged.

## Non-goals

- Thinking on stand-ups, agendas, positions, rebuttals, reviews, chat, or staff steps.
- Changing the model allowlist or Settings.
- A larger catalogue cache, or a new reasoning module.

## Files

- `backend/lambda/admin/board_budget.py` — `think`, low effort, one headroom, the cut-off retry, and the prose drop
- `backend/lambda/admin/board_meeting.py` — the challenge and synthesis pass `phase_budget`
- `backend/lambda/admin/test_board_reasoning.py`
- `docs/architecture/executive-board.md`

## Invariants this change preserves

- A model that can turn reasoning off still gets `enabled: false` except when the caller passes `think=True`. The log tag does not decide.
- A model that requires reasoning still uses its lowest effort. On a thinking call the 1000-token headroom is added once.
- A 400 that does not say reasoning is unsupported is not retried. An effort or `exclude` rejection still uses the existing adjustment.
- Stand-up synthesis keeps the 2200-token ceiling and the tag `board_meeting_synthesis`.
- `extract_message_text` still returns a prose reasoning field. Chat, the statement parser, and the other readers keep that behaviour.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_reasoning test_linkedin_reasoning test_board.TestMeetings -v` in `backend/lambda/admin`.

`python3 -m ruff check` on the touched modules. `pre-commit run check-file-length`, `check-test-focus`, `check-pii` and `validate-agent-rules` on the touched files.

## Rollback

Revert the commit. Deep-dive challenge and synthesis follow the catalogue policy again.

## Open questions

None.
