# Plan: Phase 3 follow-up

**Status**: Implemented
**Zone**: yellow

The second review of pull request 834. No contract edit. The publish gate stays.

## Goal

Make decision rights, the catalog sweep, strategy turns, and operator tasks match what the settings screen says.

- A veto demotes a class key only once Do is already in effect, or a hold override is already 0. Saving Do early does not trip the class breaker. After that veto, a wider Do returns when the key is eligible again, including clearing the class breaker.
- Code close, code production, and listing import follow the table. Blank and Ask stay founder approvals. Hold uses that class's window when it is longer than 0. An eligible Do runs. Publish stays on the approval gate. A listing Ask does not schedule the sweep. A listing Do does not stretch a 0-hour import to 24 hours.
- Strategy position and challenge turns add the usual reasoning headroom.
- The new-task form can assign an operator. An operator alias never replaces a seat row, so an inactive seat stays inactive for duties.
- Opening the review still skips the model and stores the deterministic snapshot. A memo draft may add a trailing period or quote on the stop line. Hold-hour checks read the ramp only for Do or a tripped breaker.

## Non-goals

- Changing the publish gate, the phase timeout, or the contracts.
- Counting an unedited founder approval on the ramp. Ask does not build the streak.
- Making Do sticky through a quiet fortnight. Eligibility still needs ten actions inside 14 days.

## Files

- `board_ramp.py`, `board_holds.py`, `board_operators.py`, `board_staff.py`, `board_tools_core.py`, `board_meeting.py`, `board_cycle.py`, `board_review.py`, `board_catalog_import.py`, `board_catalog_bulk.py`
- Admin task form, assignee labels, decision-rights copy
- `docs/architecture/executive-board.md`

## Invariants this change preserves

- No model call on an HTTP path.
- New settings still default to today's behaviour.
- Allowlisted files do not grow past the recorded cap. A file that shrinks lowers its cap.
- Facebook and Instagram posts stay approvals.

## Done when

Unit tests cover a premature Do veto, Do returning after a real veto, code and listing rights, the listing sweep, strategy token headroom, a stored review read, operator lookup that keeps the seat, and the new-task operator option. `python3 -m ruff check` passes on the touched modules. The mock console can save Spend as Ask and create a task for an operator.

## Rollback

Revert the pull request. Stored decision rights stay. Older code ignores them.
