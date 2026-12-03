# Plan: Fix the prospect identity review

**Status**: Implemented
**Zone**: yellow

## Goal

A new prospect still skips a pipeline duplicate and an organisation already listed in siutindei, and the lookup no longer crashes or calls Aurora on every row when the organisation cache or the view is unavailable.

## Non-goals

- Rewriting prospects already stored.
- Editing `contracts/**`.
- Growing `board_prospects.py` or `board_outreach.py` past the allowlist. Lower the number when a file shrinks.
- Replacing `v_catalog_health` or `v_provider_pipeline`.
- Dropping `has_listing` from `v_board_organisations`. `CREATE OR REPLACE VIEW` cannot drop a column, and that failure already stopped this script once.

## Fixes

1. Cache organisation rows in parts under 300 KB, and catch a DynamoDB `ClientError` from the write. The upsert still creates the row. `refresh_caches` records the failure and still refreshes provider counts.
2. The view returns one row per approved organisation per activity district. `review_status` is `approved` and `status` is `operational` or `closed_temporarily`, the same gate as `v_catalog_health`. Organisations with no activity are absent. `has_listing` stays and is always true so the column list does not change. The matcher ignores a row with `has_listing` false or a non-approved `review_status`.
3. A prospect is skipped when its district is any of that organisation's districts, including a second branch.
4. A listing key with an empty or `unknown` district is not a dedupe key. Two same-name prospects with no district stay two rows.
5. A new non-empty website replaces the stored one and is indexed. The previous address is kept under `raw.otherWebsites`.
6. CSV import returns `skippedNames`. `force: true` on the import, or a `force` column, creates the row anyway. The owner checkbox sends that flag. Staff and intel still skip.
7. `upsert` returns `UpsertOutcome`. A skip has `row is None` and `reason`. Callers no longer read `prospectId` off the skip payload.
8. A failed organisation lookup is cached for 15 minutes under `product:organisations:v2`. Later upserts fail open without another Data API call until that entry expires. The hourly refresh still retries. The schema custom resource applies `receivables.sql`; the cache covers the gap before that apply succeeds.

## Files

- `backend/lambda/admin/board_prospect_identity.py`
- `backend/lambda/admin/board_prospects.py`
- `backend/lambda/admin/board_product.py`
- `backend/lambda/admin/board_outreach.py` — the tool op stays a call into the identity module
- `backend/lambda/admin/board_routes.py` — pass `force`
- `backend/lambda/siutindei_schema/receivables.sql` and `scripts/siutindei/receivables.sql`
- `apps/admin_web` pipeline import: checkbox, skipped names, mock
- Tests and `docs/architecture/executive-board.md`

## Invariants this change preserves

- The same registrable domain, phone, or Places id still updates one prospect.
- An owner upsert may still change type. Any other source leaves the stored type in place.
- Personal addresses stay off `contact`.
- An Aurora or cache-write failure still creates the prospect after the mirror check misses.
- Both copies of `receivables.sql` stay identical.

## Done when

`python3 -m unittest discover -p 'test_*.py'` in `backend/lambda/admin` and `backend/lambda/siutindei_schema`. `python3 -m ruff check` on the touched Python. `pre-commit run check-file-length`, `check-test-focus`, `check-pii`, and `validate-agent-rules`. Admin web `npm run test:unit` for the import mutation. The import control is exercised in the mock console.

## Rollback

Revert the commit. The previous view can be restored by applying the previous `receivables.sql`. Prospects created before the revert stay.

## Open questions

None.
