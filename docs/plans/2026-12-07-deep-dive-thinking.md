# Plan: Think on the deep-dive challenge and the minutes

**Status**: Done
**Zone**: yellow

## Goal

Let a deep dive think while it weighs the room, and keep every other board call on the existing rule: reasoning off when the model allows it. The trace has its own 800-token cap, the answer keeps the budget it already had, and a thought is not parsed as the reply.

## Non-goals

- Thinking on stand-ups, agendas, positions, rebuttals, reviews, chat, or staff steps.
- Changing the model allowlist or Settings.
- A larger catalogue cache, or a new reasoning module.

## Files

- `backend/lambda/admin/board_budget.py` — the two tags, the extra tokens, and a fallback when the model rejects a bounded trace
- `backend/lambda/admin/board_meeting.py` — deep-dive synthesis uses its own tag; those two calls add the trace budget
- `backend/lambda/admin/openrouter_message.py` — an empty answer does not fall back to a prose trace
- `backend/lambda/admin/test_board_reasoning.py`
- `docs/architecture/executive-board.md`

## Invariants this change preserves

- A model that can turn reasoning off still gets `enabled: false` on every call except the two deep-dive tags.
- A model that requires reasoning still uses its lowest effort and the existing 1000-token headroom.
- A 400 that is not about reasoning is not retried.
- Stand-up synthesis keeps the 2200-token ceiling and the tag `board_meeting_synthesis`.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_reasoning test_linkedin_reasoning test_board.BoardMeetingTests.test_standup_runs_all_phases_inline -v` in `backend/lambda/admin`.

`python3 -m ruff check` on the touched modules. `pre-commit run check-file-length`, `check-test-focus`, `check-pii` and `validate-agent-rules` on the touched files.

## Rollback

Revert the commit. Deep-dive challenge and synthesis follow the catalogue policy again.

## Open questions

None.
