# Plan: Store an H.264 MP4 without playing it

**Status**: Active
**Zone**: yellow

## Goal

A 2.9 MB H.264 MP4 attaches to a LinkedIn draft. Prepare must not fail
with "The video could not be read" because the browser `<video>` element
never got a duration.

## Non-goals

- Raising the 3 MB stored cap
- Playing HEVC in Chrome
- Changing LinkedIn's publish Videos API

## Files

- `apps/admin_web/src/lib/fitLinkedInVideo.ts`
- `apps/admin_web/src/lib/fitLinkedInVideo.test.ts`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.tsx`
- `backend/lambda/admin/linkedin_media.py`
- `backend/lambda/admin/test_linkedin_media.py`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- HEVC and QuickTime still re-encode
- A stored video stays H.264 MP4 under 3 MB and at least 75 KB
- Playback still starts on the file-picker gesture when a clip must be
  re-encoded (iPad)

## Done when

- An H.264 MP4 already under 3 MB is stored from the file bytes even when
  `HTMLVideoElement.play` rejects
- Duration comes from the `mvhd` box when present
- Lambda accepts Safari recorder brands (`iso4`, `iso5`, `iso6`, `mp71`)
- `npm run test:unit` in `apps/admin_web` and
  `python3 -m unittest test_linkedin_media -v` in `backend/lambda/admin`

## Rollback

Revert the pull request. The previous prepare path waits on `<video>`
duration for every file.

## Open questions

None.
