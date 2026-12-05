# Plan: Fix the review of the task stops

**Status**: Done
**Zone**: yellow

## Goal

Close the gaps found in the review of the task stops: the tool digest
keeps the newest calls and their full ids, a page is still checked when
the link differs only by scheme or `www`, two short qualify runs pause
only through the next day, draft meeting actions are allowed, an
unchanged deliverable is closed before a review call, an unreadable
review is closed instead of parked for the founder, stale duties are
aged from when they were parked and named on the headline, the ignore
box keeps handles with dots and stored phones, place conflicts use the
link and not the street, and the mock console keeps saved settings
across a reload.

## Non-goals

- No change to `contracts/` or to `write_blocked`.
- `board_staff.py` stays in its current formatted shape. Unwrapping it
  would put it over the file-length ceiling this branch already lowered.
  The test file's reflow is reverted, because tests are not under that
  ceiling.
- Paid ads stay off. Nothing is posted or sent.

## Files

- `board_personas.py` — newest 12 tool results, full call ids
- `board_catalog_pause.py` — normalised page links, one spare fetch, a
  wider cancel scan, board-made cancels ignored, address not a place
- `board_targets.py` — two short runs pause through the next day only
- `board_staff_assign.py` — drafts allowed, in-person only when the seat
  must attend, persona tools checked for a persona assignee
- `board_staff_review.py`, `board_staff_review_read.py` — skip a repeat
  deliverable before the model; close an unreadable review
- `board_duty_stale.py`, `board_review.py` — age from the park time, and
  put the count and the briefs under `tasks`
- `board_staff.py` — record who cancelled
- Settings ignore box and the mock snapshot
- `test_board_staff.py` — drop the formatter-only reflow
- `docs/architecture/executive-board.md`

## Invariants this change preserves

- A cancelled catalog sheet in an import phase that is waiting for
  Import or Skip is not auto-closed.
- An unreadable review does not increment revisions and does not count
  as a return.
- Approving a send stays with the founder.
- The static ignore file still matches. Settings entries add to it.
- File-length allowances only shrink.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_catalog_pause test_board_staff_review_read test_board_staff_assign test_board_duty_stale test_board_targets test_board_tool_digest test_board_staff test_board_review -v` in `backend/lambda/admin`.

`python3 -m ruff check` on the touched modules. `pre-commit run check-file-length`, `check-test-focus`, `check-pii` and `validate-agent-rules` on the touched files.

`npm run test:unit` in `apps/admin_web`. The describe switch and the ignore box are saved in the mock console and still there after a reload.

## Rollback

Revert the branch. Empty `boundaries.inboundIgnore` and `catalog.enrichEnabled` true restore the previous duty behaviour.

## Open questions

None.
