# Plan: Name the competitor on market change notes

**Status**: Implemented
**Zone**: yellow

## Goal

Change-note bullets in the weekly market brief and on the Market tab
name the watchlist competitor, so a line like "No changes detected…"
is readable without opening the URL.

## Non-goals

- No change to how page hashes are compared or when a note is written.
- No rewrite of existing Dynamo change rows (live notes resolve the
  name from `watchId` when `watchName` is missing).
- No contract or CDK change.

## Files

- `backend/lambda/admin/board_intel.py` — store `watchName`; format brief
  bullets with name, summary, and URL
- `backend/lambda/admin/test_board_intel.py` — crawl stores the name;
  brief lines include it; old notes still resolve via `watchId`
- `apps/admin_web/src/lib/board/types.ts` — optional `watchName`
- `apps/admin_web/src/lib/mock/fixtures.ts` — fixture carries the name
- `apps/admin_web/src/components/board/BoardMarketSection.tsx` — show
  the name on the change note
- `apps/admin_web/src/components/board/BoardMarketSection.test.tsx`
- `docs/architecture/executive-board.md` — one sentence on the field
- `docs/plans/2026-12-09-market-change-competitor-name.md`
- `docs/plans/README.md`

## Invariants this change preserves

- A hash match still writes no note.
- The desk summary is still one model line (≤200 chars); the name is
  metadata around it, not part of the model prompt.
- `intel_get_changes` keeps returning the same digests and keys.

## Done when

- `python3 -m unittest test_board_intel.py` in `backend/lambda/admin`
- `npm run test:unit -- src/components/board/BoardMarketSection.test.tsx`
  and `npm run lint` in `apps/admin_web`

## Rollback

Revert the commit. New notes stop carrying `watchName`; the UI and
brief fall back to summary and URL only.

## Open questions

None.
