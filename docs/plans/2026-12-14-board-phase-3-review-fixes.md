# Plan: Phase 3 review fixes

**Status**: Implemented
**Zone**: red

The founder asked for every issue from the review of pull request 834, including the contract edit. The 100-second phase timeout stays. `board_publish_gate.py` stays.

## Goal

Make the phase 3 behaviour match the plan:

- A Monday strategy meeting asks the agenda call and the position and challenge turns to think.
- The memo model runs only in the scheduled compile. Opening the review does not call it and does not store that draft. A draft that misses the stop line or the word limit is discarded. A thinking draft gets the usual token headroom.
- Ask waits for founder approval. Hold uses that class's own window. Do runs immediately only after that class key has ten trailing clean, unedited actions. Publish has no Do.
- A veto clears that class key only. A right set on the wider class stays, and stops applying to the vetoed key until it is eligible again.
- Decision classes and `code_close` live in the staff contract.
- An edited approval breaks the clean run. An unedited founder approval stays off the ramp.
- Operator ids are assignees in the console, labelled from the contract. A task uses one active member's brief and tools. Seat overrides reject operator ids. An inactive colliding seat still resolves when another member is active.

## Non-goals

- Raising the phase timeout, editing the publish gate, or deleting seats.
- Turning memo mail on, or defaulting any class to Do.

## Files

- `contracts/board-staff.json`, then `scripts/sync-contracts.py`
- `board_ramp.py`, `board_operators.py`, `board_cycle.py`, `board_budget.py`, `board_holds.py`, `board_meeting.py`, `board_memo.py`, `board_review.py`, `board_routes.py`, `board_staff.py`, `board_tools.py`, `board_tools_core.py`, `board_phase2.py`, `board_store.py`
- Admin settings, task assignee choices, and `docs/architecture/executive-board.md`

## Invariants this change preserves

- No model call on an HTTP path.
- New settings still default to today's behaviour.
- Allowlisted files do not grow.
- Old seat ids still resolve.

## Done when

The new unit tests cover thinking on a strategy agenda, a review read that does not call the model, ask / hold / do, an edited approval, operator tools, and a seat-override rejection of an operator id. `python3 scripts/check-contracts.py` passes.

## Rollback

Revert the pull request. Stored decision rights and an optional `edited` flag on a hold are ignored by older code.
