# Plan: Photo cards, carousels and a picture library for the board

**Status**: Implemented
**Zone**: yellow

## Goal

The board can make a post out of photographs, not only out of type on a colour.

1. **A picture library.** A picture goes in with a record of whose it is and how they said yes, and with a statement that no child can be recognised in it. A picture without that record is refused. The stored copy is a re-encoded JPEG with no camera data and no location.
2. **Two photo templates.** `photo` fills the card with one picture and puts the plate, the headline, the paper ticket and the footer on top. `prints` lays one to four pictures on a colour as tilted paper prints. Both draw in the feed, square and story sizes.
3. **Carousels.** An Instagram feed item may carry `slides`: two to six cards, each with its own template and fields. A picture can be cut across slides (`slice`) so a panorama swipes without a seam. The whole carousel is one Instagram post and one approval.
4. **The founder sees every slide.** The approval card in the console shows each picture in order and says that all of them are posted.
5. **The seat is told.** The weekly brief names the photo templates, the slide shape and the pictures in the library.

## Non-goals

- A console page to upload pictures. The console's API routes are listed one by one in `backend/infrastructure/lib/admin-api-live-routes.ts`, which is red. The library is reachable through the partner API in this change. The console page and its routes follow in a separate change once the founder approves that edit.
- Reels and any other video.
- A Facebook post with several pictures. Slides on a Facebook item are refused.
- Fetching a picture from a web address. Bytes are uploaded by someone who records the yes.
- New channels, statuses or board tools (`contracts/**` is red).
- Uploads above 4 MB. A Lambda request is capped at 6 MB and the upload travels as base64.

## Files

- `backend/lambda/admin/board_pictures.py` (new): library store, validation, re-encoding
- `backend/lambda/admin/board_pictures_http.py` (new): `/content/pictures` routes
- `backend/lambda/admin/board_creative_photo.py` (new): `photo` and `prints`
- `backend/lambda/admin/board_content_render.py` (new): rendering moved out of `board_content.py`, slides, picture checks
- `backend/lambda/admin/board_content.py`: thinner `render_item`, `slides` on the row, carousel publish. May not grow (allowlist).
- `backend/lambda/admin/board_content_http.py`: hand `/content/pictures` on, check pictures before a row is saved, JPEG data URLs
- `backend/lambda/admin/board_ig_publish.py`: `publish_ig_carousel`
- `backend/lambda/admin/board_publish_gate.py`: slides in the digest, `carousel` on the preview
- `backend/lambda/admin/board_content_brief.py`: slide checks, brief text, library list
- `backend/lambda/admin/board_tools_content.py`: `slides` in the `content_stage_items` schema
- `backend/lambda/admin/test_board_pictures.py`, `test_board_creative_photo.py`, `test_board_content_slides.py` (new; the render, check, approval, route and brief cases for slides live here), plus additions to `test_board_ig_publish.py`
- `scripts/file-length-allowlist.txt`: `board_content.py` lowered from 789 to 778
- `apps/admin_web/src/components/board/BoardSocialPostPreview.tsx` and its test, `BoardContentSection.tsx` and its test, `apps/admin_web/src/lib/board/social.ts`, `apps/admin_web/src/lib/mock/socialApprovals.ts`, `apps/admin_web/src/lib/mock/routes/social.test.ts`
- `docs/architecture/executive-board.md`

## Invariants this change preserves

- Nothing reaches Facebook or Instagram without the founder's approval. A carousel is one `content_publish` approval.
- What the founder approved is what goes out. Slides are part of the digest, so a change to any slide after approval reopens the item. A picture id never changes what it points at.
- A row with no slides keeps the digest it has today, so items already approved and scheduled at release still publish.
- A picture is used only while it is in the library. A missing picture stops the render, and stops the publish at the slot.
- Copy rules apply to every slide: Traditional Chinese only, 赤柱, no product claims, headline length.
- Text cards render byte for byte as before. An item with no slides and a text template is untouched.
- An Instagram carousel counts once against the daily publish cap. Nothing is published when the op deadline runs out part way: the post is only created by the last call.
- Partner API responses for the library carry no image bytes and no links.
- `board_content.py`, `board_routes.py` and `board_store.py` do not grow.

## Done when

- `python3 -m unittest discover -p 'test_*.py'` in `backend/lambda/admin` passes, with new tests that show:
  - an upload without the consent record, or without the no-children statement, is refused; a non-image, an oversized file and an oversized image are refused; the stored JPEG has no EXIF;
  - `photo` and `prints` draw at feed, square and story size, and a story keeps its words inside the safe area;
  - a three-slide item renders three pictures, a panorama slice differs per slide, and a slide that names a picture outside the library is refused;
  - the digest of a row without slides is unchanged, and changes when a slide changes;
  - the carousel publish creates one child per slide, then the parent, then publishes once, and stops before publishing when the deadline is spent;
  - the creative route returns a JPEG data URL for a photo card.
- `npm run test:unit`, `npm run lint` and `npm run build` in `apps/admin_web` pass; the preview test shows six slides in order and the carousel sentence.
- In the fixture console (`npm run dev:mock`), a carousel approval shows every slide in order.
- `pre-commit run check-file-length --all-files`, `check-pii`, `validate-agent-rules`, `check-test-focus`.

Not provable here: the Graph calls against the live Instagram account. The carousel path follows Meta's documented three steps and is covered with a scripted Graph in tests. The first real carousel should be approved with someone watching.

## Rollback

Revert this change. Rows that carry `slides` or a photo template then draw as a `spotlight` text card from the row's own fields, so veto any such item still waiting before reverting. A carousel that was approved and is waiting for its slot does not go out after a revert: the older digest leaves the slides out, so the item fails as changed after approval. Library rows and their files stay in the table and the bucket and are ignored.

## Open questions

- The console upload page needs the founder's approval for the route edit (red).
- Six slides is set by the 25-second publish budget, not by Instagram. It can rise once real timings are known.
