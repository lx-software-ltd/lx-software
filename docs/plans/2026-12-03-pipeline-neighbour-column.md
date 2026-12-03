# Plan: Pipeline neighbour column and partial district filter

**Status**: Implemented
**Zone**: yellow

## Goal

The Pipeline table shows a Neighbour column between District and Score. Stanley is the neighbourhood; Southern stays the district. The district filter matches a partial name, so Sou lists Southern.

## Non-goals

- A neighbour filter of its own.
- Changing how a prospect is deduped. The stored district stays the 18-district name.
- Editing `contracts/**`.
- Growing `board_prospects.py` or `apps/admin_web/src/lib/board/types.ts`. Lower the allowance when a file shrinks.

## Files

- `backend/lambda/admin/board_prospect_neighbour.py` — neighbourhood display name from the catalog areas.
- `backend/lambda/admin/board_prospects.py` — store `neighbour` on upsert and return it. District list filter is a case-insensitive substring.
- `apps/admin_web/src/lib/board/prospectList.ts` — the same district match in the table.
- `apps/admin_web/src/components/board/BoardPipelineSection.tsx` — the column, between District and Stage.
- `apps/admin_web/src/lib/board/types.ts` — optional `neighbour` on the prospect, with no extra lines.
- `docs/architecture/executive-board.md` §10.2 — one sentence.

## Invariants this change preserves

- Stage, type, score, and text filters still apply. All still hides suppressed rows.
- A district argument of Stanley is stored as Southern. The neighbourhood is a separate field.
- Stanley Street in Central is not the Stanley neighbourhood.
- An update that names no neighbourhood keeps the one already stored.

## Done when

`python3 -m unittest test_board_pipeline_neighbour.py` in `backend/lambda/admin`. `npm run test:unit` and `npm run lint` in `apps/admin_web`. The mock Pipeline shows Stanley and Sou keeps only Southern.

## Rollback

Revert the commit. The column disappears and the district box is exact again. Stored `neighbour` values are ignored.

## Open questions

None.
