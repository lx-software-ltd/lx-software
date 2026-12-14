# Plan: Ramp follow-up after phase 3

**Status**: Implemented
**Zone**: yellow

## Goal

Keep a saved Ask or Hold when the ramp demotes, and make listing decisions mean what the settings say.

- Demotion clears a Do on the exact key, and the hold override. Ask and Hold stay.
- An approval that expired is not a founder rejection, so the listing sweep may ask again.
- A member's bulk import is listing import, the same class as a sheet import.
- A promotion the founder opened from the review page does not count toward the member's streak.
- Ask mode reads the approval list once per tick, and only when a sheet needs an ask. A pending sheet ask is reused. A pending bulk ask keeps the current limit, and that write lands only while the ask is still pending.

## Non-goals

- Contract edits, the publish gate, and the 100-second phase timeout.
- Editing `board_code.py`. The review-page promotion is recognised from the approval it already writes (`context.kind` `schedule` on `code_production`).
- The unused-code deletion, and a live OpenRouter timing run.

## Files

- `backend/lambda/admin/board_ramp.py`
- `backend/lambda/admin/board_holds.py`
- `backend/lambda/admin/board_catalog_import.py` (the sweep loop moves to `board_ramp`, so this file shrinks)
- `backend/lambda/admin/board_tools_catalog.py` (the bulk-import description)
- `docs/architecture/executive-board.md`
- Tests in `test_board_holds.py`

## Invariants this change preserves

- A Do on the exact key is still cleared once it was running and the veto rate is over 10%, and the class breaker still trips.
- A wider right, such as `spend`, stays.
- A founder rejection of a listing ask still sticks.
- Ask and a blank right still do not build the streak. A member's own code-production approval under Hold or Do still does.
- Social posts stay approvals.

## Done when

The new tests fail before the change and pass after. `python3 -m ruff check` and mypy pass on the touched modules. `pre-commit run check-file-length` passes. `board_ramp.py` stays under 500. Section 8.2 and the admin catalog note match the listing right.

## Rollback

Revert the commit. Stored decision rights are unchanged. The next demotion stops removing Ask and Hold.

## Open questions

None. The review-page promotion is detected from `context.kind == "schedule"` on `code_production`, which is the shape `queue_promote_approval` already stores.
