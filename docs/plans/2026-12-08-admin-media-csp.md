# Plan: Show draft pictures and play draft videos

**Status**: Active
**Zone**: red

The admin page policy is in `backend/infrastructure/**`. The owner approved
the write in chat on 2026-12-08 ("fix them all") and approved the review
follow-up ("fix all the 7 identified issues").

## Goal

A saved draft picture paints again, and a saved draft video can play. The
same rule lets the prepare step read a clip whose length is not in the file
header. The mock server sends the policy built from the same directives as
the distribution, so a preview or a prepare player that the live policy
would block fails the smoke test.

## Non-goals

- Widening `img-src`. Pictures, and the picture-fit fallback, stay on `data:` addresses.
- Changing the prepare algorithm, the stored bytes, or which pictures a draft can hold
- Changing which stacks a push to `main` deploys

## Files

- `backend/infrastructure/lib/admin-content-security-policy.ts`
- `backend/infrastructure/lib/package.json`
- `backend/infrastructure/lib/lxsoftware-admin-web-stack.ts`
- `backend/infrastructure/test/lxsoftware-admin-web-stack.test.ts`
- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.tsx`
- `apps/admin_web/src/components/linkedin/LinkedInPostPicture.test.tsx`
- `apps/admin_web/src/lib/fitLinkedInImage.ts`
- `apps/admin_web/src/lib/fitLinkedInImage.test.ts`
- `apps/admin_web/vite.config.ts`
- `apps/admin_web/e2e/linkedin-image-resize.spec.ts`
- `apps/admin_web/e2e/linkedin-video-policy.spec.ts`
- `apps/admin_web/e2e/fixtures/four-seconds.mp4`
- `apps/admin_web/e2e/mobile-smoke.spec.ts`
- `docs/architecture/security.md`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- `img-src` stays `'self' data:`
- `connect-src`, `script-src`, and `frame-src` on the distribution stay as they are
- A picture stays an `img`. A video stays a `video` with controls
- An extra picture is still requested with `mediaId`
- One video byte string keeps one blob address until the last preview unmounts
- Merging still deploys through the existing workflows

## Deploy

A push to `main` that touches `backend/infrastructure/**` runs Deploy Backend.
With `CDK_STACKS` unset, that deploys `lxsoftware-public-www`, `lxsoftware`,
and `lxsoftware-admin-web`. A push that touches `apps/admin_web/**` runs
Deploy Admin Web, and that workflow also runs again after Deploy Backend
succeeds. A response-headers policy applies to the next response. It does
not need a CloudFront invalidation.

## Done when

- A picture `src` starts with `data:image/`
- A video `src` is a `blob:` address, two previews of one video share that address, and the element has `d-block`
- The picture-fit fallback loads a `data:` address and does not call `createObjectURL`
- The stack policy is the shared directive string, including `media-src 'self' blob:`
- The mock dev server and `preview:mock` send `mockAdminContentSecurityPolicy()`, and the smoke test compares the header to that string
- A clip whose `mvhd` duration is unknown is prepared in the browser under that policy, and the error is not "The video could not be read."
- The phone board section select retries until the chosen value sticks
- `npm run test:unit` and `npm run lint` in `apps/admin_web`
- `npm test` and `npm run build` in `backend/infrastructure`
- `npx playwright test e2e/linkedin-image-resize.spec.ts e2e/linkedin-video-policy.spec.ts --project=desktop`
- `npx playwright test e2e/mobile-smoke.spec.ts --project=phone -g "board sections stay reachable"`

## Rollback

Revert the pull request. The next push to `main` runs Deploy Backend and
Deploy Admin Web again. Pictures go back to a `blob:` address and the
policy no longer names `media-src`.

## Open questions

None.
