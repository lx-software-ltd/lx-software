# Plan: Board fixes before phase 3

**Status**: In progress
**Zone**: yellow, plus the red answer route the founder allowed (P1)

## Goal

Close the four faults that block phase 3, then the five smaller ones, as specified in pull request 820. Packages G1 to G9. The recommended answers are the ones this change follows.

## Non-goals

- Phase 3 packages D1, D2, D3, D4, D6, D7, D8 and D9. The readiness document says not to build them yet.
- D5 Search Console. P8 says yes, and the tool still needs its credential and the `add-board-tool` / `cdk-parameter` steps. It is not in this change.
- Raising the 100-second phase timeout.
- Changing the AWS cap default (P5). The founder sets HKD 3,500 in settings, or leaves 2,000.
- Overwriting stored `propose` cells (P9). The founder sets those five seats to `act` in the console.
- Changing the weekly partnerships target in code (P10).
- C4 and C8.

## Decisions this change follows

- P1. The answer route is owner-only. One row in `admin-api-routes.ts`, one check in `write_blocked`.
- P2. An ask is due 48 hours after it is first raised, moved to 18:00. Weekends count.
- P3. Removing a listing never goes ahead on silence. The class list and the word check both refuse it.

## Files

- `board_factsheet.py`, `board_sheet.py`, `board_meeting_positions.py` — G1
- `board_meeting.py`, `board_meeting_json.py`, `board_minutes.py`, `board_personas.py` — G2
- `board_founder.py`, `board_asks.py`, `board_delegate.py`, the review and minutes views, the two red files — G3
- `board_lessons.py`, `board_tools.py`, `board_publish_gate.py` — G4
- `board_calendar.py`, `board_calendar_rules.py`, `BoardCalendarSection.tsx` — G5
- `board_meeting_room.py`, `board_phase2.py` — G6
- `board_actions.py`, `board_review.py` — G7
- `board_stuck.py` — G8
- `board_duty_yield.py` — G9
- `docs/architecture/executive-board.md` and `docs/deployment/admin-website.md`

## Invariants this change preserves

- Nothing outside-facing happens on silence. The new class list makes that stricter.
- Owner-only writes stay owner-only. The answer path is on that list.
- A lesson reaches a prompt only after the merge and the 48-hour veto. An unquoted note never blocks a proposal.
- A new setting defaults to today's behaviour. The tools cap stays HKD 2,000 and the rate stays 7.8 until the founder changes them.
- The stand-up stays under 150,000 prompt tokens.
- The publish gate's publish decision is unchanged. It writes lessons through the same function as every other rejection.
- A deep dive still invites the whole roster and still uses tools. The no-tools sentence is on the stand-up only.
- The headline template stays off until `phase2.headlineFromTemplate`.

## Done when

- The tests named on each package pass.
- A partner key is refused with 403 on the answer path.
- The review shows open asks, drops, blocks and duty figures.
- Docs name the new behaviour.

## Follow-up from the second review

- Yes and no release or hold a decision ask. A fact ask records the answer and does not create a task.
- A stuck item leaves only on outcome close, or on outcome task when the staff task is created. An assignee and a date without outcome task do not cover it, and the streak stays when staff is off or the task is not created.
- An answered decision ask is not raised again for 14 days, the same window as a fact ask.
- A different district or neighbourhood is a different action, including Kowloon City against Kwun Tong, and Repulse Bay against Stanley.
- The sheet prints "Unknown to the board" only from an explicit `unknowns` list. This change does not fill that list. A fact the pack cannot hold, such as whether the founder sent an email by hand, is a fact ask the chair writes. Missing reach, outreach, and prior sessions stay off the sheet.
- Lens memory is written when the meeting is stored. A failed run does not write it, so a same-day retry still hears finance on the day the cap is crossed.

## Rollback

Revert the commit. The answer route is unused until the admin stack is deployed. Do not deploy from this change.
