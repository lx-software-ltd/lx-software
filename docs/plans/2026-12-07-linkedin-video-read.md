# Plan: Store an H.264 MP4 without playing it

**Status**: Active
**Zone**: yellow

## Goal

An H.264 MP4 that the admin Lambda will store attaches to a LinkedIn draft
without waiting on `<video>` for a duration. The browser and the Lambda use
the same major-brand list. A clip that must be re-encoded keeps its picture
shape, and a missing duration is not treated as permission to store the file.

The original 2.9 MB upload was not replayed. This change covers an H.264
file whose header duration is known. An HEVC file still needs this browser
to decode it.

## Non-goals

- Raising the 3 MB stored cap
- Storing HEVC or QuickTime as-is
- Changing LinkedIn's publish Videos API
- Claiming the original file is fixed without its codec

## Files

- `apps/admin_web/src/lib/fitLinkedInVideo.ts`
- `apps/admin_web/src/lib/fitLinkedInVideo.test.ts`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInDraftsSection.test.tsx`
- `backend/lambda/admin/linkedin_media.py`
- `backend/lambda/admin/test_linkedin_media.py`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- HEVC and QuickTime still re-encode
- A stored video stays H.264 MP4 under 3 MB and at least 75 KB
- A pass-through file is 3 seconds to 30 minutes
- Playback still starts on the file-picker gesture when a clip might need
  re-encoding, because an iPad only allows `play()` from that gesture.
  The player is released as soon as the file will be stored unchanged
- The re-encode canvas uses the picture size. It does not substitute 640×360

## Done when

- An H.264 MP4 already under 3 MB, with a stored brand and a real `mvhd`
  duration, is stored from the file bytes even when `HTMLVideoElement.play`
  rejects
- An all-ones `mvhd` duration is unknown. The file is not stored until the
  player, or the caller, supplies a duration in range
- A brand outside `_MP4_BRANDS` is re-encoded. `mp71` is not in that set
- Re-encode waits for `videoWidth` and `videoHeight` before sizing the canvas
- HEVC that this browser cannot decode names HEVC in the error
- A refused upload shows the API `message`, not `Admin API request failed`
- `npm run test:unit` in `apps/admin_web` and
  `python3 -m unittest test_linkedin_media -v` in `backend/lambda/admin`

## Rollback

Revert the pull request. The previous prepare path waits on `<video>`
duration for every file and accepts a smaller brand list.

## Open questions

The original 2.9 MB file was not replayed here. If it is HEVC, prepare still
depends on this browser decoding it.
