# Plan: Update the live URL on a posted LinkedIn row

**Status**: Draft
**Zone**: yellow

## Goal

On LinkedIn → Posted, the owner can paste the address of a post they reuploaded on LinkedIn. Saving stores that address on the same row. When the address carries a different `urn:li:share:` or `urn:li:ugcPost:` id, the stored reaction, comment, and impression counts are cleared so the next analytics pass reads the live post.

## Non-goals

- Resolving a copied activity link (`…activity-…` or `urn:li:activity:`) into a share id. Analytics still reads only a share or ugcPost id.
- Editing the post text from the Posted table.
- Changing who may call mark-posted. The partner key still cannot.

## Files

- `apps/admin_web/src/components/linkedin/LinkedInPublishedSection.tsx` — row editor and kebab action.
- `apps/admin_web/src/lib/linkedinModel.ts` — read a share or ugcPost id from an address.
- `apps/admin_web/src/lib/expandedRecord.ts` — `linkedin-posted` row parameter.
- `apps/admin_web/src/lib/statementBookTabs.ts` and `apps/admin_web/src/pages/StatementBookPage.tsx` — keep that parameter while Posted is open.
- `apps/admin_web/src/components/linkedin/LinkedInTab.tsx` — drop it when leaving Posted.
- `backend/lambda/admin/linkedin_relink.py` — replace the live address and drop counts when the id changes. `linkedin_store.mark_posted` delegates here so the file-length ceiling on `linkedin_store.py` does not grow.
- `docs/deployment/admin-website.md` — one sentence on the Posted action.

## Invariants this change preserves

- A pasted address must still be an `https://www.linkedin.com/` or `https://linkedin.com/` URL.
- An archived post stays archived.
- Mark posted on a draft still publishes that draft.
- The same share or ugcPost id keeps the stored counts and the posted time.
- Profile impressions, reactions, and comments still come from the analytics app on the next pass.

## Done when

- `python3 -m unittest test_linkedin_relink test_linkedin.LinkedInStoreTests.test_mark_posted_requires_a_linkedin_url test_linkedin.LinkedInStoreTests.test_mark_posted_records_the_company_page` in `backend/lambda/admin`.
- `npm run test:unit` in `apps/admin_web` for the posted section, the model helper, and the statement-book row parameter.
- The mock console: open Posted, paste a share address, save, and see the row keep that address with the previous counts cleared.

## Rollback

Revert the commit. Posted rows go back to Open and Copy URL. A URL already saved stays on the row.

## Open questions

None.
