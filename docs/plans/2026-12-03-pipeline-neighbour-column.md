# Plan: Pipeline neighbour column and partial district filter

**Status**: Implemented
**Zone**: yellow

## Goal

The Pipeline table shows a Neighbourhood column between District and Score. Stanley is the neighbourhood; Southern stays the district. The district box matches a partial district or neighbourhood name, so Sou lists Southern and Stanley lists that row. The staff list stays an exact district name, so Sha does not return both Sha Tin and Sham Shui Po. A stored neighbourhood is shown only when it still belongs to the row's district.

## Non-goals

- A neighbour filter of its own.
- Changing how a prospect is deduped. The stored district stays the 18-district name.
- Editing `contracts/**`.
- Growing `board_prospects.py`, `types.ts`, or `fixtures.ts`. Lower the allowance when a file shrinks.

## Files

- `backend/lambda/admin/board_prospect_neighbour.py` — neighbourhood display name from the catalog areas.
- `backend/lambda/admin/board_prospects.py` — store `neighbour` on upsert and return it. The list filter stays an exact district name.
- `apps/admin_web/src/lib/board/prospectList.ts` — the table's partial match, including the neighbourhood.
- `apps/admin_web/src/components/board/BoardPipelineSection.tsx` — the column, between District and Stage, headed Neighbourhood.
- `apps/admin_web/src/lib/board/prospect.ts` — the prospect types, with the usual blank line between them. `types.ts` re-exports them so the allowlisted file can shrink.
- `apps/admin_web/src/lib/mock/prospectFixtures.ts` — the two pipeline rows, with `neighbour` on its own line. `fixtures.ts` re-exports them.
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
