# Plan: Match the LinkedIn preview and drop the dead frame lock

**Status**: Done
**Zone**: yellow

## Goal

Several pictures in the post preview use LinkedIn's collage: two side by side, three with one large and two stacked, four in a grid, and any further pictures behind a `+N` on the fourth. Opening a picture shows previous and next. Those controls stay put and are disabled at the ends. A tall picture or video scales down to fit the screen and keeps its own shape. The late width and height stamp on a loaded picture is removed, because the stylesheet already keeps the shape.

## Non-goals

- Re-encoding a stored video
- Changing the editor's remove list
- Changing how many pictures a draft can hold

## Files

- `apps/admin_web/src/components/linkedin/LinkedInPreviewGallery.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPreviewGallery.test.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostAttachments.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.test.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.test.tsx`
- `apps/admin_web/src/styles/linkedin.css`
- `apps/admin_web/src/index.css`
- `apps/admin_web/src/styles/shell.css`
- `apps/admin_web/e2e/linkedin-preview-carousel.spec.ts`
- `apps/admin_web/e2e/linkedin-video-aspect.spec.ts`

## Invariants this change preserves

- One picture or one video stays a single frame under the text.
- The editor still offers a remove control for each picture.
- A picture stays an `img` from a `data:` address. A video stays a `video` from a `blob:` address.

## Done when

- The gallery test loads real picture bytes, opens the second picture, keeps Next in place when it becomes disabled, moves with the arrow keys and a swipe, and closes when that picture is removed.
- A five-picture collage shows four tiles and `+1`.
- `npx eslint` on the edited files.
- The mock console shows two pictures side by side under the text, and a tall frame is no taller than 70% of the screen.

## Rollback

Revert this change. Several pictures go back to the one-at-a-time strip.

## Open questions

None.
