# Plan: A console form for the content plan

**Status**: Implemented
**Zone**: yellow

## Goal

The weekly content plan reads three settings under `boundaries.content`:
posts per week on each channel, the pillars, and the voice. They have
never left their defaults (7 Facebook, 7 Instagram, 7 stories, 2 SEO),
because nothing lets the founder change them:

- `PUT /settings` accepts `boundaries.content`, but no screen sends it.
- `PUT /boundaries`, which the Boundaries card uses, ignores `content`.
- Both routes are owner-only, so an API key cannot set them either.

The founder approved a new cadence, pillars and voice on 2 December 2026
and they could not be applied. This change adds a **Content plan** card
to Settings so the owner can set them.

Writing the tests first showed two more reasons the settings had no
effect, both in the Lambda:

- The story count could not be saved over HTTP. The stored key is the
  channel id `instagram_story`. The wire codec decodes that key as
  `instagramStory` on the way in, so the Lambda kept 7 and stored the
  new number under a key nothing reads.
- `voice` was stored and never read. The weekly brief did not quote it.

## Non-goals

- No route change and no change to who may write settings. The card
  uses the existing owner-only `PUT /settings`.
- No change to `contracts/wire-format.json`. See the open questions.
- No change to the posting windows, the languages or the assisted
  channels. The card sends them back as it found them.
- No change to the values. The founder enters them.

## Files

- `apps/admin_web/src/lib/board/contentPlan.ts` (new): the plan's shape,
  reading it from the boundaries, and building the settings patch.
- `apps/admin_web/src/components/board/BoardContentPlanCard.tsx` (new).
- `apps/admin_web/src/hooks/useBoardContentPlan.ts` (new): its own save
  state, on the existing settings mutation.
- `apps/admin_web/src/hooks/useBoard.ts`: the settings patch may carry
  part of the boundaries.
- `apps/admin_web/src/components/board/ExecutiveBoardTab.tsx`: mount the
  card under Boundaries.
- `apps/admin_web/src/lib/mock/routes/board.ts`, `context.ts`: the mock
  `PUT /settings` keeps a boundaries patch, without growing the file.
- `backend/lambda/admin/board_store.py`: `perWeek` keys are stored as
  channel ids whichever way the codec spelled them.
- `backend/lambda/admin/board_content_brief.py`: the weekly brief quotes
  the voice, up to 600 characters, so the listings keep their room.
- Tests: `contentPlan.test.ts`, `BoardContentPlanCard.test.tsx`,
  `useBoardContentPlan.test.ts`, and Lambda tests that the owner's
  `PUT /settings` saves the plan, leaves the other boundaries alone, and
  changes what the weekly brief asks for.
- Docs: `apps/admin_web/docs/UI_COMPONENTS.md`,
  `docs/architecture/executive-board.md` §10.3.

## Invariants this change preserves

- Settings writes stay owner-only. `write_blocked` is not touched.
- Saving the content plan does not send holds, reply policy or
  escalation keywords, so it cannot overwrite a change the board made to
  them since the page loaded.
- Keys of `boundaries.content` that the card does not edit are sent back
  unchanged. The Lambda replaces `content` as a whole.
- Zero posts on every channel still pauses the weekly plan.
- No allow-listed file grows.

## Done when

- `npm run test:unit`, `npm run lint` and `npm run build` pass in
  `apps/admin_web`.
- `python3 -m unittest discover -p 'test_*.py'` passes in
  `backend/lambda/admin`.
- `pre-commit run --all-files` passes.
- In `npm run dev:mock`: change the counts, the pillars and the voice,
  save, reload, and see them kept. Save Boundaries afterwards and see
  the content plan kept.

## Rollback

Revert the commits. Saved settings stay as the owner left them.

## Open questions

- Posting windows are not on the card. Add them if the founder wants to
  move the 10:00 and 20:00 slots.
- The codec's own answer to a data key that looks like a field name is
  an entry in `contracts/wire-format.json` (`"perWeek": 1` under
  `mapFields`). That file is red zone and needs the owner's approval. If
  it is approved later, the key handling in `board_store.py` and the
  `instagramStory` spelling in the SPA both go.
