# Plan: Show draft pictures and play draft videos

**Status**: Active
**Zone**: red

The admin page policy is in `backend/infrastructure/**`. The owner asked for
this change after the live console blocked the preview.

## Goal

A saved draft picture paints again, and a saved draft video can play. The
mock server sends the same picture and video rules, so a preview that the
live policy would block fails the smoke test.

## Non-goals

- Widening `img-src`. Pictures stay on `data:` addresses.
- Changing how a video is prepared or stored
- Changing which pictures a draft can hold

## Files

- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.test.tsx`
- `apps/admin_web/e2e/linkedin-image-resize.spec.ts`
- `apps/admin_web/vite.config.ts`
- `backend/infrastructure/lib/lxsoftware-admin-web-stack.ts`
- `backend/infrastructure/test/lxsoftware-admin-web-stack.test.ts`
- `docs/architecture/security.md`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- `img-src` stays `'self' data:`
- `connect-src`, `script-src`, and `frame-src` stay as they are
- A picture stays an `img`. A video stays a `video` with controls
- An extra picture is still requested with `mediaId`
- The video blob address is revoked when the preview unmounts or the bytes change

## Done when

- A picture `src` starts with `data:image/`
- A video `src` is a `blob:` address and the element has `d-block`
- The admin web stack policy contains `media-src 'self' blob:` and the same `img-src`
- The mock server sends those two directives, and the draft JPEG smoke test reads them
- `npm run test:unit` and `npm run lint` in `apps/admin_web`
- `npm test` and `npm run build` in `backend/infrastructure`
- `npx playwright test e2e/linkedin-image-resize.spec.ts --project=desktop`

## Rollback

Revert the pull request. Pictures go back to a `blob:` address and the
policy no longer names `media-src`. Redeploy `lxsoftware-admin-web`.

## Open questions

None.
