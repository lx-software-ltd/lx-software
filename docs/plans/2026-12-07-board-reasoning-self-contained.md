# Plan: Board reasoning stands on its own

**Status**: Implemented
**Zone**: yellow

## Goal

The Siutindei board no longer calls `linkedin_reasoning`. Each board completion still turns reasoning off when that model's catalogue row allows it. When the row says reasoning is mandatory, or the call is rejected with that 400, the call uses the lowest effort, leaves the trace out of the reply, and adds 1000 tokens to that call's own ceiling. The disabled attempt and the retry share one timeout. The board keeps its own catalogue cache for ten minutes, and a failed read is tried again after a minute.

`docs/plans/2026-12-07-board-reasoning-policy.md` had the board call the LinkedIn helper so one Lambda would share one cache. A learned rejection would then change the other product's next call. This plan withdraws that sharing.

## Non-goals

- Changing LinkedIn draft tokens, voice, or the draft retry inside `linkedin_reasoning.chat`.
- Moving the public-key router, the House Finance reads, or the LinkedIn schedules out of board-named files. Those stay, and the pull request names them.
- A billed OpenRouter completion.
- Choosing a different Settings model.

## Files

- `backend/lambda/admin/board_reasoning.py` — catalogue read, effort choice, and the 400 retry for the board
- `backend/lambda/admin/board_budget.py` — call that module from `board_completion`
- `backend/lambda/admin/linkedin_reasoning.py` — drop `policy_after_rejection`, which only the board called
- `backend/lambda/admin/test_board_reasoning.py`
- `docs/architecture/executive-board.md`
- `docs/plans/2026-12-07-board-reasoning-policy.md` — point at this plan for the helper choice

## Invariants this change preserves

- A model that can turn reasoning off keeps the caller's token allowance.
- JSON mode, tools, temperature, the executive-board key, `data_collection: deny`, and model fallbacks stay.
- A 400 that is not a reasoning refusal is not retried.
- The first attempt keeps the caller's timeout and wall clock. Only the retry is capped to the time still left.
- Usage is recorded once, after a call succeeds.
- No `board_*.py` module imports `linkedin_*`.

## Done when

- A mandatory model on a 900-token agenda is called at the lowest effort with 1900 tokens.
- A board rejection does not satisfy a later LinkedIn `policy_for` for that slug.
- `python3 -m unittest test_board_reasoning test_linkedin_reasoning` passes.
- `ruff check` on the touched Python passes.

## Rollback

Revert the commit. Board calls use `linkedin_reasoning` again.

## Open questions

None.
