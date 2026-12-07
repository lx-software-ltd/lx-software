# Plan: Preview several pictures as a carousel

**Status**: Superseded by `docs/plans/2026-12-08-linkedin-preview-review.md`
**Zone**: yellow

## Goal

When a draft has more than one picture, the post preview shows one at a time, with previous and next, and a count such as `1/3`. Each frame keeps its own shape. The editor still lists every picture so one can be removed.

## Non-goals

- Changing how many pictures a draft can hold
- Re-encoding the stored file
- Turning the editor list into a carousel

## Files

- `apps/admin_web/src/components/linkedin/LinkedInPreviewCarousel.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostAttachments.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.test.tsx`
- `apps/admin_web/src/styles/shell.css`
- `apps/admin_web/e2e/linkedin-preview-carousel.spec.ts`

## Invariants this change preserves

- One picture or one video in the preview stays a single frame, under the text, at its own ratio.
- The editor still offers a remove control for each picture.
- A picture stays an `img` from a `data:` address. A video stays a `video` from a `blob:` address.

## Done when

- The drafts unit test moves a three-picture preview from `1/3` to `3/3` and back, and the editor still lists every remove control.
- `npx eslint` on the edited files.
- In the mock console, adding a second picture shows `1/2` under the text, and Next moves to `2/2`.

## Rollback

Revert this change. Several pictures stack again in the preview.

## Open questions

None.
