# Plan: Keep a draft video at its own shape

**Status**: Done
**Zone**: yellow

## Goal

A saved draft video paints at the shape of its own frame. The player no longer uses the browser's 300 by 150 box, which stretches the picture to fill it.

## Non-goals

- Re-encoding the stored file
- Changing how a picture is fitted
- Changing the page policy

## Files

- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.test.tsx`
- `apps/admin_web/src/styles/shell.css`
- `apps/admin_web/e2e/linkedin-video-aspect.spec.ts`

## Invariants this change preserves

- A video stays a `video` with controls, played from a `blob:` address.
- A picture stays an `img` from a `data:` address.
- The editor and the post preview still share one blob address for one video.

## Done when

- `npx vitest run src/components/linkedin/LinkedInPostPicture.test.tsx` passes, including a portrait frame that sets the player's width, height, and aspect ratio.
- `npm run lint` in `apps/admin_web`.
- In the mock console, a 4:3 clip in the draft preview has a player box of about 4:3, and the picture is not stretched.

## Rollback

Revert this change. The player goes back to the default box.

## Open questions

None.
