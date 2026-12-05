# Plan: Stop tasks the founder has to cancel

**Status**: Done
**Zone**: yellow

## Goal

Stop the board opening tasks that end in the founder's cancel queue:
catalog sheets that repeat after a cancel, reviews that cannot be read,
inbound replies that are proposed again after a rejection, claim flags on
reports, meeting actions no seat can finish, a qualify target that cannot
be met, messages with no text, and duty tasks left parked for days.

## Non-goals

- No change to `contracts/` or to `write_blocked`.
- The founder still turns duties, the micro-batch and the weekly target
  on or off. This change adds the describe switch and makes 0 mean off.
- Do not put a person's name, phone or email in source. The ignore list
  the founder types is stored in settings.

## Files

- `board_catalog_pause.py` — describe switch, cancel cooldown, non-family
  rows, page name check, describe batch sized to the fetch cap
- `board_staff_review_read.py` — one retry when a review is not JSON, and
  no second review of an unchanged deliverable
- `board_staff_assign.py` — refuse a meeting action the seat cannot do,
  and close a task when an inbound reply is rejected
- `board_duty_stale.py` — close duty and target tasks parked for three days
- `board_review_claims.py` — skip the headline and qualify reports, and
  treat "nothing was sent" as not a claim
- `board_targets.py`, `board_delegate.py`, `board_store.py` — 0 qualified
  per week means no qualify task; two short runs skip the next day
- `board_inbound_ignore.py`, `board_meta_triage.py` — settings entries and
  no task for a message with no text
- `board_personas.py` — tool-result digest kept across steps
- Settings card: describe switch and an ignore-list box
- `docs/architecture/executive-board.md` — the new stops

## Invariants this change preserves

- A cancelled catalog sheet in an import phase that is waiting for
  Import or Skip is not auto-closed.
- An unreadable review does not increment revisions and does not count
  as a return.
- Approving a send stays with the founder. Rejecting an inbound reply
  closes that task instead of drafting another.
- The static ignore file still matches. Settings entries add to it.
- File-length allowances only shrink.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_catalog test_board_catalog_pause test_board_review test_board_staff_review_read test_board_staff_assign test_board_duty_stale test_board_inbound_ignore test_board_delegate test_board_outreach -v` in `backend/lambda/admin`.

`python3 -m ruff check` on the touched modules. `pre-commit run check-file-length`, `check-test-focus`, `check-pii` and `validate-agent-rules` on the touched files.

`npm run test:unit` in `apps/admin_web` for the settings card. The describe switch and the ignore box are toggled in the mock console.

## Rollback

Revert the branch. Empty `boundaries.inboundIgnore` and `catalog.enrichEnabled` true restore the previous duty behaviour.

## Open questions

None.
