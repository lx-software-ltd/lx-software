# Plan: Phase 3 remainder, except unused-code deletion

**Status**: Implemented
**Zone**: red

The founder approved this set in chat on 14 Dec 2026, including the contract edits. Deleting unused code (E4) is out of this change. Raising the 100-second phase timeout is out of this change.

## Goal

Ship the rest of phase 3 that does not delete code:

- D8. Strategy and memo use their own model kinds. Both default to the deep-dive model already on the key (`anthropic/claude-sonnet-4`). Reasoning is on for the strategy chair phases and for a memo draft.
- D3. The Monday 06:00 HKT slot starts a deep dive whose stored purpose is `strategy`, with a topic so the empty-topic rule does not turn it back into a stand-up. Other mornings stay on the founder's default mode.
- D4. A memo model draft exists. It stays off until `phase2.memoModel` is on. A failed or over-budget call keeps today's deterministic memo. `phase2.memoMail` stays off, so 07:30 mail stays the digest.
- D6. A class is eligible for promotion after 10 unedited approvals (a trailing run of clean actions, still under the 2% veto rate), replacing the 30-action rule. One veto of a promoted class sends it back. A decision-rights table on settings can say do, hold, or ask per class. An empty table is today's hold behaviour. The publish gate is unchanged.
- E1. The eight persona defaults describe a directory where parents find a Saturday activity.
- E2. Each of the fifteen seats names one of six operators (growth, catalog, analyst, engineer, trust, support). An active member lets a task be assigned to that operator id. The seat records stay, so stored tasks and duties keep their assignees.

## Non-goals

- E4, and any deletion of seat records, duties, or tools.
- A higher phase timeout, a new meeting mode, or a new EventBridge rule.
- A new OpenRouter slug. This environment has no OpenRouter key, so the live timing call is not run here.
- Turning memo mail on, or loosening a class to `do` by default.
- Editing `board_publish_gate.py`.
- The proposed decision-rights table in the programme doc. Those rows were not assumed.

## Files

- `contracts/executive-board.json`, `contracts/board-staff.json`, then `scripts/sync-contracts.py`
- `backend/lambda/admin/board_cycle.py`, `board_ramp.py`, `board_operators.py` (new)
- `board_budget.py`, `board_meeting.py`, `board_meeting_json.py`, `board_memo.py`, `board_phase2.py`, `board_holds.py`, `board_routes.py`, `board_store.py`, `board_staff.py`, `board_review.py`
- Admin settings: model kinds, Monday copy, memo-model switch, decision-rights table
- Tests named in the evidence section

## Invariants this change preserves

- No model call on an HTTP path. The memo model runs inside the scheduled compile, and only when the setting is on.
- Defaults of the new settings match today: memo model off, memo mail off, decision rights empty, Monday is the only morning that changes mode.
- `phaseOpenRouterTimeoutSeconds` stays 100.
- Allowlisted files do not grow. `board_meeting.py` shrinks because the schedule body moves out.
- Old seat ids still resolve. Operator ids are an extra way to assign a task.

## Done when

- A Monday morning trigger stores `mode=deepDive`, `purpose=strategy`, and a non-empty topic. A Tuesday morning stays a stand-up. The chair model kind for that meeting is `strategy`, and the strategy chair phases think.
- With the memo model off, compile still stores the deterministic memo. With it on, a patched completion is stored, and a failed completion falls back.
- Promotion needs 10 trailing clean actions and a veto rate at or under 2%. A veto of a promoted class clears the promotion.
- Persona text no longer describes a booking app. Every seat has an operator, and the six operator ids match the programme.
- `python3 scripts/check-contracts.py` passes. The admin unit tests and the settings Vitest pass. The settings screen shows the new controls in the mock console.

## Rollback

Revert the pull request. Stored meetings gain an optional `purpose`. Stored settings gain optional model slugs and phase-2 keys that old code ignores. Seat documents gain `operator`, which old code ignores. The ramp threshold change is the behaviour to revert if promotion becomes too quick.
