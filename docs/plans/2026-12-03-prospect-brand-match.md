# Plan: Match a prospect to an ingested organisation by brand

**Status**: Implemented
**Zone**: yellow

## Goal

A prospect whose name adds a venue, such as Anastassia's Art House (Stanley Plaza), is the same organisation as the ingested listing Anastassia's Art House (Stanley Plaza Studio) in that district, and is not created again.

## Non-goals

- Rewriting prospects already stored. The owner suppresses the rows that are already in the pipeline.
- Treating two brands in different districts as one prospect.
- Growing `board_catalog_candidates.py`.

## How

`board_hk.brand` drops a trailing parenthetical, a trailing ` @ venue`, and a trailing ` - <district>`. The catalog `listing_key` and the organisation-name compare both use that brand, then the existing district rule.

## Files

- `backend/lambda/admin/board_hk.py`
- `backend/lambda/admin/board_catalog_candidates.py` — `listing_key` only
- `backend/lambda/admin/board_prospect_identity.py`
- `backend/lambda/admin/test_board_prospects.py`
- `docs/architecture/executive-board.md` §10.2

## Invariants this change preserves

- A different district stays a second prospect.
- A name with no district does not merge with another row of that name.
- Domain, phone, and Places id dedupe stay as they are.

## Done when

`python3 -m unittest test_board_prospects` in `backend/lambda/admin` with `AWS_DEFAULT_REGION=ap-southeast-1`. `ruff check` on the touched modules. `pre-commit run check-file-length` on `board_catalog_candidates.py`.

## Rollback

Revert the commit. Prospects created before the revert stay.

## Open questions

None.
