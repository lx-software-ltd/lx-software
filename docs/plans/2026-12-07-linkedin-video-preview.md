# Plan: Play a stored LinkedIn video under its label

**Status**: Done. The blob picture address was blocked by the page policy. Follow-up: `docs/plans/2026-12-08-admin-media-csp.md`.
**Zone**: yellow

## Goal

The draft preview plays a stored MP4 on iPad, and each picture or the video
sits under the "Pictures or videos" label and in the post preview.

## Non-goals

- Changing how a video is prepared or stored
- Changing LinkedIn's publish upload
- Changing which pictures a draft can hold, or how they are removed
- Restoring scene, expression, and caption after a video replaces a drawing

## Files

- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.test.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostAttachments.tsx`
- `apps/admin_web/e2e/linkedin-image-resize.spec.ts`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- The preview still loads bytes from the draft image route, with `mediaId`
  for an extra picture
- A picture stays an `img`. A video stays a `video` with controls
- The object address is revoked when the preview unmounts or the bytes change
- The gallery keeps its order and its remove buttons

## Done when

- A stored video is given a `blob:` address, and the element has `d-block`
- A stored picture and an extra picture do the same
- `npm run test:unit` and `npm run lint` in `apps/admin_web`
- The draft JPEG smoke test reads the stored bytes from the blob address

## Rollback

Revert the pull request. The gallery goes back to a `data:` address and an
inline element.

## Open questions

None.
