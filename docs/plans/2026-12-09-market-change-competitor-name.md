# Plan: Name the competitor on market change notes

**Status**: Implemented
**Zone**: yellow

## Goal

Change-note bullets in the weekly market brief and on the Market tab
name the watchlist competitor. A desk summary that says nothing
changed is not filed as a note.

## Non-goals

- No rewrite of existing Dynamo change rows (live notes resolve the
  name from `watchId` when `watchName` is missing).
- No contract or CDK change.
- No change to the page-hash comparison itself; only whether a hash
  miss becomes a stored note after the desk summary.

## Files

- `backend/lambda/admin/board_intel.py` — store `watchName`; skip empty
  desk summaries; format brief bullets
- `backend/lambda/admin/board_intel_notes.py` — brief line, empty-summary
  check, raw watch name map
- `backend/lambda/admin/board_tools_intel.py` — `intel_get_changes`
  description mentions `watchName`
- `backend/lambda/admin/test_board_intel.py`
- `apps/admin_web/src/lib/board/types.ts` — optional `watchName`
- `apps/admin_web/src/lib/mock/fixtures.ts` — fixture carries the name
- `apps/admin_web/src/components/board/BoardMarketSection.tsx` — live
  name wins; stored name for a deleted watch
- `apps/admin_web/src/components/board/BoardMarketSection.test.tsx`
- `scripts/file-length-allowlist.txt` — +1 for types and fixtures
- `docs/architecture/executive-board.md`
- `docs/plans/2026-12-09-market-change-competitor-name.md`
- `docs/plans/README.md`

## Invariants this change preserves

- A hash match still writes no note.
- The desk summary is still one model line (≤200 chars); the name is
  metadata around it, not part of the model prompt.
- `intel_get_changes` still returns digests and keys, and may also
  return `watchName`.
- The live watchlist name for a `watchId` wins over stored `watchName`.

## Done when

- `AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_intel.py`
  in `backend/lambda/admin`
- `npm run test:unit -- src/components/board/BoardMarketSection.test.tsx`
  and `npm run lint` in `apps/admin_web`

## Rollback

Revert the commits. New notes stop carrying `watchName` and empty
summaries are filed again; the UI and brief fall back to summary and
URL only.

## Open questions

None.
