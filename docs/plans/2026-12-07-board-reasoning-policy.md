# Plan: Board calls use the draft reasoning policy

**Status**: Implemented. The helper choice below is withdrawn: the board now owns the policy in `board_reasoning.py`. See [`2026-12-07-board-reasoning-self-contained.md`](2026-12-07-board-reasoning-self-contained.md).
**Zone**: yellow

## Goal

Give every Executive Board model call the same reasoning decision as a LinkedIn draft. Turn reasoning off when the model's catalogue row allows it. When the row says reasoning is mandatory, or the call is rejected with that 400, send the lowest effort, leave the trace out of the reply, and add 1000 tokens to that call's own allowance. The disabled attempt and its retry share one timeout.

This is the failure from 4 and 5 December: stand-up and deep-dive models spent the 900-token agenda and the 800-token review thinking, and the client parsed the trace as the answer.

## Non-goals

- Raising the brief cut or carrying scratchpad notes between tool rounds.
- Renaming `linkedin_reasoning`. The board uses that helper so one Lambda keeps one catalogue cache.
- A billed OpenRouter completion.
- Choosing a different Settings model. The code follows whatever slug Settings already has.

## Files

- `backend/lambda/admin/linkedin_reasoning.py` — the 400 retry as a function the board can call
- `backend/lambda/admin/board_budget.py` — apply the policy inside `board_completion`
- `backend/lambda/admin/test_board_reasoning.py`
- `backend/lambda/admin/test_board.py` and `test_board_tools.py` — a catalogue GET is not a chat
- `docs/architecture/executive-board.md`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- A model that can turn reasoning off keeps the caller's token allowance.
- JSON mode, tools, temperature, the executive-board key, `data_collection: deny`, and model fallbacks stay.
- A 400 that is not a reasoning refusal is not retried.
- The first attempt keeps the caller's timeout and wall clock. Only the retry is capped to the time still left.
- Usage is recorded once, after a call succeeds.

## Done when

- A mandatory model on a 900-token agenda is called at the lowest effort with 1900 tokens.
- A 400 that says reasoning is mandatory retries once inside the same deadline, then one adjustment if `exclude` or the effort is rejected.
- `python3 -m unittest test_board_reasoning test_linkedin_reasoning test_board.BoardMeetingTests.test_standup_runs_all_phases_inline` passes.
- `ruff check` and mypy on the touched Python pass.

## Rollback

Revert the commit. Board calls send no reasoning field again.

## Open questions

None.
