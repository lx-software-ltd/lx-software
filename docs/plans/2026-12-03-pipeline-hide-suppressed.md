# Plan: Pipeline All hides suppressed rows

**Status**: Implemented
**Zone**: yellow

## Goal

The Pipeline table's All view omits prospects whose stage is `suppressed`. Choosing that stage still lists them. A merge leaves the extra row stored, and All was showing those copies beside the keeper.

## Non-goals

- Deleting prospect rows. The board API has no prospect delete.
- Changing which stages a merge writes.

## Files

- `apps/admin_web/src/lib/board/prospectList.ts` — the stage rule.
- `apps/admin_web/src/lib/board/prospectList.test.ts` — All omits suppressed; the suppressed stage shows them.
- `apps/admin_web/src/components/board/BoardPipelineSection.tsx` — use the rule.
- `docs/architecture/executive-board.md` §10.2 — one sentence.

## Invariants this change preserves

- Stage, type, district, score, and text filters still apply.
- Suppress, decline, park, and qualify still write the same stages.

## Done when

`npm run test:unit` in `apps/admin_web` passes.

## Rollback

Revert the commit. Suppressed rows show under All again.

## Open questions

None.
