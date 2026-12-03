# Plan: Pipeline skips duplicates and organisations already in siutindei

**Status**: Implemented
**Zone**: yellow

## Goal

Adding a prospect attaches it to the pipeline row for the same organisation, and does not create a row when that organisation already exists in siutindei.

## Non-goals

- Rewriting or merging prospects already stored. Rows that are duplicates today stay until the owner merges them.
- Editing `contracts/**` (red). The daily qualify brief is built in `board_targets.py`.
- Growing `board_prospects.py` (allowlisted at 631 lines) or `board_catalog_candidates.py` (allowlisted at 871).
- A new product tool, or changing `v_provider_pipeline` (it stays the 50-row sign-up list).

## How identity works after this

Two checks run inside `upsert`, before a new `prospectId` is minted. Both also apply to CSV import and to `outreach_upsert_prospect`.

**Same pipeline row.** Keep today's key: registrable domain, else E.164 phone, else Places id. Also treat `listing_key(name, district)` as the same row when the district is a real canonical district. That key is the normalised name (letters, digits, and CJK only) plus the canonical district, the same key the catalog mirror uses. "Art Venture" and "ArtVenture" in Sha Tin are one prospect. The same name in two districts stays two prospects. A name with no district does not merge with another row of the same name. A new non-empty website replaces the stored one and is indexed. The previous address is kept under `raw.otherWebsites`.

**Already in siutindei.** Skip the create when either of these hits:

- The listing mirror already has that `listing_key`, or a `geo|` key when the prospect carries coordinates. This covers organisations imported through the catalog.
- The cached organisation list from `v_board_organisations` contains the same normalised name. The view is one row per approved organisation per activity district (`review_status` approved, `status` operational or closed temporarily, and only organisations that have an activity). A district on both sides must match, including a second branch. When the prospect district is unknown, skip only if exactly one organisation has that name. Several organisations with that name and no district on the prospect do not skip. Unlisted and unapproved organisations are not in the view.

A skip returns `created: false` and `reason: "already in siutindei"` with the organisation id when the view supplied one. No prospect row is written. The qualify brief tells the seat that this result means the organisation is already in the product, so it should move on.

When the Data API errors, the mirror check still applies. If the mirror also misses, the prospect is created and the failure is logged as `board_prospect_org_lookup_failed`. An Aurora blip must not freeze every new prospect.

The view is cached with the other product reads (`BOARD_CACHE_REFRESH_TTL_HOURS`). `board_api` is granted `SELECT` on it. Both copies of `receivables.sql` stay identical.

## Files

- `backend/lambda/admin/board_prospect_identity.py` — the two checks. New file, so the allowlisted modules do not grow.
- `backend/lambda/admin/board_prospects.py` — call the checks from `upsert`. Move the domain, phone, and key helpers out so this file does not grow. Re-export them for existing imports.
- `backend/lambda/admin/board_product.py` — load and cache `v_board_organisations`.
- `backend/lambda/admin/board_targets.py` — one sentence on the qualify brief for a skip.
- `backend/lambda/siutindei_schema/receivables.sql` and `scripts/siutindei/receivables.sql` — the view and the grant.
- `backend/lambda/admin/test_board_prospects.py` — same name and district collapses; a different district does not; a mirror hit and a view hit do not create a row; a Data API error still creates when the mirror misses. The current Twin test expects two rows and changes with this.
- `docs/architecture/executive-board.md` §10.2 — the two checks.

## Invariants this change preserves

- The same registrable domain, phone, or Places id still updates one prospect.
- An owner upsert may still change type. Any other source leaves the stored type in place.
- Personal addresses stay off `contact`.
- Catalog import and the listing mirror keep their own duplicate rules.
- `v_provider_pipeline` and its 50-row tool stay as they are.

## Done when

`python3 -m unittest discover -p 'test_*.py' -v` in `backend/lambda/admin` and in `backend/lambda/siutindei_schema`. `python3 -m ruff check` on the touched Python. `pre-commit run check-file-length`, `check-test-focus`, `check-pii`, and `validate-agent-rules` on the touched files. `board_prospects.py` is still 631 lines or fewer.

## Rollback

Revert the commit. Dropping the view is `DROP VIEW IF EXISTS v_board_organisations`. Prospects created before the revert stay.

## Open questions

None. Existing duplicate rows are left for an owner merge.
