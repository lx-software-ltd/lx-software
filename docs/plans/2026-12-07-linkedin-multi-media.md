# Plan: Several pictures or one video on a LinkedIn post

**Status**: Implemented
**Zone**: yellow

## Goal

A draft can hold the drawn picture plus more pictures, up to 20, and publish them as one LinkedIn multi-image post. A video stays one file and cannot sit with pictures.

## Non-goals

- A new API Gateway route. Image reads, uploads, and deletes stay on `/posts/{id}/image`. An extra file uses the `mediaId` query.
- Several videos in one post. The Posts API does not accept that.
- Changing how a cartoon is drawn, or the character sheet.

## Files

- `backend/lambda/admin/linkedin_gallery.py` — extra files, publish assembly, and the image HTTP handlers moved here so `linkedin.py` can shrink.
- `backend/lambda/admin/linkedin_store.py` — `media` on the public post. Image byte helpers delegate to the gallery.
- `backend/lambda/admin/linkedin_api.py` — `create_post` accepts a multi-image `content` object.
- `backend/lambda/admin/linkedin.py` — publish sends that object.
- `apps/admin_web` draft editor, hook, model, and mock route.
- `docs/deployment/admin-website.md` — the publish paragraph.

## Invariants this change preserves

- One ready picture or one ready video still publishes as `content.media`.
- A redraw still owns the first slot. Further uploads do not replace a picture that is drawing.
- Rows stay under the `LINKEDIN#` prefix. Bytes stay in the private assets bucket.
- `LxSoftwareLinkedinEnabled` and `LxSoftwareLinkedinPublishEnabled` still default off.

## Done when

`python3 -m unittest test_linkedin_gallery test_linkedin_media test_linkedin_video test_linkedin_api` in `backend/lambda/admin`. `npm run test:unit` in `apps/admin_web` for the draft editor. The mock console attaches two pictures to a draft and removes one. `ruff check` and the file-length, test-focus, PII, and agent-rules hooks pass on the touched files.

## Rollback

Revert the commit. Drafts that already stored `media` keep those fields; the previous code ignores them and publishes the first picture only.

## Open questions

None. LinkedIn's multi-image post is 2 to 20 images. One video cannot share that post.
