# Plan: Show the calendar picture on an approval

**Status**: Implemented
**Zone**: yellow

## Goal

The Approvals card for a Facebook or Instagram post shows the rendered picture next to the caption. Today the console asks for a presigned S3 URL and puts it in an `<img>`. The admin site's content security policy allows that bucket for `connect-src` and allows `img-src` only for `'self'` and `data:`, so the browser never paints the picture.

The creative route will also return the PNG as a `data:` URL. The console paints that. An `https` asset URL is not used as an image source. A partner key without `siutindei-assets` still receives neither the presigned URL nor the inline picture.

## Non-goals

- Changing the CloudFront content security policy. That stack is red, and widening `img-src` is not required once the picture rides on the API response.
- Changing what approving does, or the ten posts already scheduled for 5 December 2026.

## Files

- `backend/lambda/admin/board_content_http.py` — include `dataUrl` on `GET .../creative/{n}`.
- `backend/lambda/admin/board_public_api.py` — strip `dataUrl` with `url` when the key lacks `siutindei-assets`.
- `apps/admin_web` — paint `dataUrl` (or a `data:` value already in `url`) on the approval preview and in the content drawer.
- Tests for the route, the redaction, and the preview component.

## Invariants this change preserves

- Owner-only routes stay owner-only. An API key still cannot approve a post.
- A key without `siutindei-assets` does not receive a usable picture URL.
- The approval still shows the caption, channel, and slot when the picture is missing.
- Mock fixtures keep returning a `data:` URL in `url`, which the console already may paint.

## Done when

- `cd backend/lambda/admin && python3 -m unittest test_board_content_http.py test_board_public_api.py`
- `npm run test:unit` and `npm run lint` in `apps/admin_web` for the touched tests
- `npm run dev:mock`: an Instagram approval shows the picture, the caption, and the slot

## Rollback

Revert the pull request. Old clients ignore `dataUrl` and keep using `url`.

## Follow-up

A store read that fails must not look like a missing picture. The creative route returns `error` and no `url` when the object cannot be read. Approvals and the content item both say the picture could not be loaded.

The console already live paints `url`. On success `url` is the same `data:` value as `dataUrl`, so that console shows the card when the Lambda deploys. A presigned `https` URL is only `url` when the PNG is too large to inline. The new console never uses that as an image source. The content item shows the same link the approval does.

## Open questions

- None. Cards are 1080px PNGs and stay under the Lambda response limit. A blob over 1.5MB is left as a link rather than inlined.
