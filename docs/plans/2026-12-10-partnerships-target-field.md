# Plan: A console field for the weekly partnerships target

**Status**: Implemented
**Zone**: yellow

## Goal

The digest and the morning qualify run read
`boundaries.outreach.targets.qualifiedPerWeek`. The owner can set it only
with an owner-signed settings call. The Settings card has the launch
listing target and no field for this number, so phase 0 step S3 cannot be
finished from the console.

Add **Qualified partnerships per week** on the Settings card, in the
operations column, directly above Catalog. Saving uses the existing
owner-only `PUT /settings`. The Lambda already clamps the number: blank
becomes 15, 0 opens no qualify task, and the maximum is 500.

## Non-goals

- No new route, and no change to who may write settings. The partner key
  stays blocked from `PUT /settings`.
- No change to `PUT /boundaries`. That route ignores `outreach`, which is
  why the field lives on the Settings card.
- No change to the launch listing target, the qualify brief, or the number
  already stored.

## Files

- `apps/admin_web/src/components/board/BoardSettingsCard.tsx`
- `apps/admin_web/src/components/board/BoardSettingsCard.test.tsx`
- `docs/architecture/executive-board.md`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- A save sends the outreach object already on the draft, with only
  `targets.qualifiedPerWeek` changed. `PUT /settings` replaces the whole
  `outreach` key, so a partial object would reset districts, types and the
  daily cap to their defaults.
- An empty field omits the key. The existing clamp then stores 15.
- 0 is a stored value. It is not treated as empty.
- Values outside 0 to 500 are not written into the draft.

## Done when

- `npm run test:unit -- src/components/board/BoardSettingsCard.test.tsx` in
  `apps/admin_web` passes.
- `npm run lint` in `apps/admin_web` passes.
- In `npm run dev:mock`, Settings shows the field, a saved number survives
  reload, 0 can be saved, and a number above 500 is refused.

## Rollback

Revert the commit. The stored number is unchanged by the revert.

## Open questions

None.
