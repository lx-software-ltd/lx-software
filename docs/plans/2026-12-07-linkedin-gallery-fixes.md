# Plan: Fix the multi-picture LinkedIn follow-ups

**Status**: Implemented
**Zone**: yellow

## Goal

A draft that already has extra pictures still records when the drawn picture was not ready. An upload while that picture is drawing does not wipe the finished panel, and the finished panel does not wipe the upload. The editor keeps picture order, labels, and bytes stable, and a batch that breaks LinkedIn's rule is refused before any file is stored.

## Non-goals

- A new API Gateway route.
- Several videos on one post.
- Counting frames inside a GIF. LinkedIn's multi-image posts accept GIF, PNG, and JPEG, up to 250 frames. The 3 MB cap stays.

## Files

- `backend/lambda/admin/linkedin_bytes.py` — picture bytes and a compare-and-swap save, so the store no longer borrows the gallery.
- `backend/lambda/admin/linkedin_gallery.py` — publish skip, upload order, cached image ids, and the image-row update the worker uses.
- `backend/lambda/admin/linkedin_image_route.py` — the image HTTP handlers, including a path that is only `/image` or `/image/{action}`.
- `backend/lambda/admin/linkedin_api.py` — `create_post` keeps its real arguments. Profile metrics move to `linkedin_member_analytics.py`.
- `apps/admin_web` gallery, draft editor, and mock route.
- `docs/deployment/admin-website.md` — the publish paragraph.

## Invariants this change preserves

- One ready picture or one ready video still publishes as `content.media`.
- A redraw still owns the first slot. An upload does not replace a picture that is drawing.
- Rows stay under the `LINKEDIN#` prefix. Bytes stay in the private assets bucket.
- `LxSoftwareLinkedinEnabled` and `LxSoftwareLinkedinPublishEnabled` still default off.

## Done when

`python3 -m unittest test_linkedin_gallery test_linkedin_media test_linkedin_api test_linkedin_video` in `backend/lambda/admin`. `npm run test:unit` for the draft editor and the mock route. The mock console refuses a video on a picture draft, and a second picture stays beside the first. `ruff check` and the file-length, test-focus, PII, and agent-rules hooks pass on the touched files.

## Rollback

Revert the commit. Drafts that stored `mediaUrn` on an extra picture keep that field; older code ignores it and uploads again.

## Open questions

None. LinkedIn's multi-image documentation lists JPG, GIF, and PNG, and a GIF may have 250 frames.
