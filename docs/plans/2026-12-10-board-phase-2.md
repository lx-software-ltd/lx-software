# Plan: Board phase 2

**Status**: Implemented, then corrected after review

The review of pull request 818 is fixed in this same plan. A lesson is merged only when the new rejection path marked it `proposed`. Cost is last month's AWS bill against the HKD 2,000 tools cap. Silence is classified from the ask and applied when the deadline passes. Each autonomy step checks its own version: a stored catalog-import hold and a stored `propose` cell are not overwritten. The 600-minute cap counts this week, a missing estimate costs 15 minutes, and the cut list is on the calendar and in the minutes. Duty counts run from the daily review, a first review is not a return, and any listed duty can be paused. The stand-up fact sheet is what the three standing voices read, and the prompt stays under 300,000 tokens. The founder approved the `contracts/board-tools.json` staff default in the phase 2 request.
**Zone**: yellow, plus the staff-tool default the founder approved in this request

## Goal

Cut the daily meeting down to the people who own the numbers, give them one shared fact sheet, and make silence, time, duties, lessons and repeated actions follow the founder's answers.

## Non-goals

- The memo cycle (D4), the scoreboard (D1) and strategy memory (D2). The fact sheet is stored so that cycle can read it later.
- Help without an approval (C4). Managers' `staff` level moves to `act` first. C4 waits until a week of that still leaves help approvals.
- Grouping approvals (C8). It is not in the approved build order.
- Switching the template headline on. It is stored beside today's seat task and stays off until the founder turns it on.
- Pausing any duty other than prospect qualification (`target-qualify`) by default. The pause list works for any duty id.

## Files

- `contracts/board-tools.json` — `staff` defaults to `act` for every manager. Approved with this phase.
- `backend/lambda/admin/board_factsheet.py` — one deterministic sheet, stored on the meeting.
- `backend/lambda/admin/board_meeting_room.py` — who speaks, and who was absent.
- `backend/lambda/admin/board_founder.py` — silence on an ask, and the 600-minute week.
- `backend/lambda/admin/board_duty_yield.py` — per-duty delivered, returned and blocked counts.
- `backend/lambda/admin/board_headline.py` — three sentences from the review JSON, shipped off.
- `backend/lambda/admin/board_phase2.py` — the new settings block and the one-time staff upgrade.
- `board_meeting.py`, `board_meeting_positions.py`, `board_actions.py`, `board_lessons.py`, `board_targets.py`, `board_review.py`, `board_store.py`, the settings page and the minutes view.

## Invariants this change preserves

- A deep dive still has tools and still invites the whole roster.
- Holds, breakers, budgets and the publish gate stay. `staff` at `act` does not raise the running-task cap or the daily budget.
- `parse_json_object_text` is unchanged.
- An action for the founder is not created as a staff task.
- A lesson is not active until it is merged and the 48-hour veto passes, or the founder confirms it. The note "Not needed, the check was done directly" does not become a rule.
- The template headline does not replace the seat task until `phase2.headlineFromTemplate` is true.
- Clearing `minutesPerWeek` to 0 stops the cut. The default is 600.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_phase2 test_board.TestMeetings.test_standup_runs_all_phases_inline test_board.TestMeetings.test_one_member_timeout_does_not_fail_the_standup test_board.TestMeetings.test_a_dismissed_action_is_not_opened_again test_board_targets.QualifyBriefTests test_board_lessons -v` in `backend/lambda/admin`.

`python3 scripts/check-contracts.py`. `python3 -m ruff check` on the touched modules. `pre-commit run check-file-length` on the touched files.

## Rollback

Revert the commits. Stored settings keep `staff` at `act` until the founder sets a cell back. Set `phase2.pausedDuties` to `[]` to resume prospect qualification, and `phase2.minutesPerWeek` to `0` to stop cutting the week.

## Open questions

None. The six approved steps are in this plan. C4 and C8 are not.
