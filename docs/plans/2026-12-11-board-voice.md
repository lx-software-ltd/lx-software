# Plan: Board voice that can be checked

**Status**: Implemented
**Zone**: yellow

## Goal

D7 from the phase 3 order. Replace the general tone line with the rules in
appendix B of the plan of record. A memo over 250 words fails a test. A
challenge over 80 words fails a test. Chair and challenger get their extra
lines.

## Non-goals

- D2, D3, D4, D5, D6, D8, D9, E1, E2, E3, E4.
- Switching the 07:30 mail to a memo.
- Raising the 100-second phase timeout.
- Rewriting staff task briefs.

## Files

- `backend/lambda/admin/board_voice.py` — the rules and the word limits.
- `backend/lambda/admin/board_personas.py` — preamble and seat/chat prompts.
- `backend/lambda/admin/board_meeting.py` — chair and member meeting roles.
- `docs/architecture/executive-board.md` — one sentence.

## Invariants this change preserves

- Never invent facts. Prefer the cheapest experiment.
- A stand-up still has no tools. A deep dive still has tools.
- Owner-only writes stay owner-only.
- The 100-second phase timeout is unchanged.

## Done when

- A member prompt contains the verdict rule and "agree".
- A chair prompt owns the scoreboard and the 600-minute cap.
- `over_limit` is true for a 251-word memo and an 81-word challenge.

`python3 -m unittest test_board_voice` in `backend/lambda/admin`.

## Rollback

Revert the commit.

## Open questions

- None. The draft text is appendix B.
