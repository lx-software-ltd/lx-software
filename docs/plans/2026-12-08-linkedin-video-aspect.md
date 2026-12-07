# Plan: Keep draft media at its own shape

**Status**: Done
**Zone**: yellow

## Goal

A saved draft picture and a saved draft video paint at the shape of their own frame. In the post preview they sit under the text.

## Non-goals

- Re-encoding the stored file
- Changing how a picture is fitted before it is stored
- Changing the page policy

## Files

- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.test.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostAttachments.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.test.tsx`
- `apps/admin_web/src/styles/shell.css`
- `apps/admin_web/e2e/linkedin-video-aspect.spec.ts`

## Invariants this change preserves

- A video stays a `video` with controls, played from a `blob:` address.
- A picture stays an `img` from a `data:` address.
- The editor and the post preview still share one blob address for one video.

## Done when

- `npx vitest run src/components/linkedin/LinkedInPostPicture.test.tsx` passes, including a portrait frame that sets the player's width, height, and aspect ratio.
- `npm run lint` in `apps/admin_web`.
- In the mock console, the stored picture and a 4:3 clip in the draft preview each match their own frame, and both sit under the post text.

## Rollback

Revert this change. The player goes back to the default box.

## Open questions

None.
