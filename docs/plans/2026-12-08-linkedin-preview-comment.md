# Plan: Put the first comment under the preview media

**Status**: Done
**Zone**: yellow

## Goal

In the LinkedIn post preview, a first comment that is present sits under the pictures or the video. The post text stays above the media.

## Non-goals

- Changing the editor field order
- Changing how the comment is stored or published
- Changing the collage or the video player

## Files

- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.test.tsx`

## Invariants this change preserves

- The post text stays above the pictures and the video.
- A preview with no first comment shows no comment line.
- A first comment with no media still appears under the post text.
- The editor's First comment field stays where it is.

## Done when

- The drafts unit test shows a stored comment after a picture and after a video, and a typed comment after a two-picture collage.
- `npx eslint` on the edited files.
- In the mock console, typing a first comment on a draft with a picture places that comment under the picture.

## Rollback

Revert this change. The first comment returns above the media.

## Open questions

None.
