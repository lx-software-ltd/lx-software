# Plan: Channel ids on the wire, and a line per keyword

**Status**: Implemented
**Zone**: yellow, plus `contracts/wire-format.json` (red, approved in chat on 2 December 2026)

## Goal

Two faults left after the Content plan card:

- A story count is a channel id, `instagram_story`. The wire codec treats that
  id as a field name and renames it to `instagramStory`, so the Lambda had to
  rename it back. The owner approved the contract entry that stops the rename.
- Escalation keywords are split, trimmed and filtered on every keystroke. Enter
  starts a line that the filter drops, so the next word is glued to the last
  keyword and that keyword no longer matches.

## Non-goals

- No change to who may write settings or boundaries.
- No change to the keyword matcher. It already matches one stored string per line.
- No change to hold hours, reply policy, or the other content settings.

## Files

- `contracts/wire-format.json`: `"perWeek": 1` under `mapFields`. Sync the
  generated copies. Do not hand-edit them.
- `backend/lambda/admin/board_store.py`: store a `perWeek` key as it arrives.
  The codec now leaves channel ids alone.
- `apps/admin_web/src/lib/board/contentPlan.ts` and the mock fixture: the
  story count is `instagram_story`, the same id the Lambda stores.
- `apps/admin_web/src/components/board/BoardBoundariesCard.tsx`: the keyword
  box keeps the text as typed. Blank lines are dropped when it saves.
- Tests for the wire round trip, the owner's save, and typing a new keyword.
- `docs/architecture/executive-board.md` §10.3: the codec note.

## Invariants this change preserves

- Settings and boundaries writes stay owner-only.
- A count is still 0 to 50. Zero on every channel still pauses the weekly plan.
- Saving boundaries still sends the whole boundaries object the card holds.
- A keyword is stored trimmed, without empty lines.
- No allow-listed file grows.

## Done when

- `python3 scripts/sync-contracts.py` and `python3 scripts/check-contracts.py`.
- `python3 -m unittest test_wire_format.py test_board_content_brief.py` in
  `backend/lambda/admin`.
- `npm run test:unit` and `npm run lint` in `apps/admin_web`.
- In `npm run dev:mock`: press Enter in Escalation keywords and type a new
  keyword; it stays on its own line and save sends it separate. The story
  count still reads and saves.

## Rollback

Revert the commits. A story count already stored as `instagram_story` is unchanged.

## Open questions

None.
