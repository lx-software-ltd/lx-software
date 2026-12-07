# Plan: Play a stored LinkedIn video under its label

**Status**: Active
**Zone**: yellow

## Goal

The draft preview plays a stored MP4 on iPad, and the picture or video
sits under the "Picture or video" label.

## Non-goals

- Changing how a video is prepared or stored
- Changing LinkedIn's publish upload
- Restoring scene, expression, and caption after a video replaces a drawing

## Files

- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.test.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.tsx`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- The preview still loads bytes from the draft image route
- A picture stays an `img`. A video stays a `video` with controls
- The object address is revoked when the preview unmounts or the bytes change

## Done when

- A stored video is given a `blob:` address, and the element has `d-block`
- A stored picture does the same
- `npm run test:unit` for the new test, then `npm run lint` in `apps/admin_web`
- The mock admin shows the media under the label

## Rollback

Revert the pull request. The preview goes back to a `data:` address and an
inline element.

## Open questions

None.
