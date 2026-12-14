# Plan: Phase 3 review round

**Status**: Implemented
**Zone**: yellow

The third review of pull request 834. No contract edit. The publish gate stays.

## Goal

Make Do reachable, and stop the listing sweep from filling or stalling the approval queue.

- An eligible Do executes, including a staging merge. Today's rule for staging stays a hold.
- A code-production approval under Hold or Do counts on the ramp, because that window is 0 and no hold runs. Ask and a blank right still do not.
- One pending listing approval per sheet or bulk source. A rejection sticks until the sheet is validated again, or the bulk count grows.
- A full approval queue skips that sheet and the sweep continues.
- Opening Edit and approving an unchanged mail body does not record an edit.
- The step help line lists seats, not operator aliases.
- Edits do not dilute the demote rate or push actions out of that window.

## Non-goals

- Counting an unedited Ask, or an unedited approval on a blank right.
- Running code production unattended while its window is 0 and Do is not eligible.
- Changing the publish gate, the phase timeout, or the contracts.

## Files

- `board_ramp.py`, `board_holds.py`, `board_staff.py`
- Admin approval editor, shared phase-2 form helper, decision-rights copy
- `docs/architecture/executive-board.md`

## Invariants this change preserves

- Ask does not build the streak. Publish and social posts stay approvals.
- Code production Hold stays an approval.
- Allowlisted files do not grow past the recorded cap.

## Done when

Unit tests cover an eligible staging Do, ten real code-production approvals, one bulk ask, a rejected sheet that stays rejected, a full queue that does not raise, an unchanged mail edit, the help roster, and edits in the demote window. `python3 -m ruff check` passes on the touched modules.

## Rollback

Revert the commit. Stored ramp rows may contain `edit` entries, which older code already ignores as actions.
