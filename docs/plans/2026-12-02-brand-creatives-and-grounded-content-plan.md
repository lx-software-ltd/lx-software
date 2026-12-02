# Plan: Brand creatives and a weekly plan grounded in real listings

**Status**: Implemented
**Zone**: yellow

## Goal

The founder called the Facebook and Instagram cards "horrendous", and the
published posts named places that are not in the catalog. Two causes sit in
the Lambda.

1. `board_creative.py` draws every card with placeholder colours, a
   placeholder logo, and Latin text at weight 100. The weight is a bug: the
   code sets the variation axes as `[width, weight]`, and the Noto Sans file
   orders them `[weight, width]`.
2. The weekly content plan gets catalog counts but no listing names, so the
   seat invents them. Nothing checks a staged item before it becomes a card.

This change:

- Redraws the five templates on the Siu Tin Dei "Small World" brand: the real
  palette, the real logo mark and wordmark, the Small World stickers, a
  street-sign plate for the neighbourhood, a headline that is fitted to its
  box, fact chips, and a bilingual sub-line. Stories keep their content inside
  the Instagram safe area.
- Fixes the variable-font weight by setting axes by name.
- Gives the weekly plan the real listings of the focus neighbourhoods and the
  card fields, inside the existing 4,000-character brief.
- Checks each staged item in code: Traditional Chinese only, the
  neighbourhood's proper Chinese name, no booking or app claims, a real site
  path, a headline short enough to read, a spotlight that names a listing on
  the site, and no repeat of a recent headline on the same channel. A failed
  item goes back to the seat with the reason. A plan can no longer overwrite
  an existing calendar row by naming its id.
- Reads the field spellings the seat has used (`title_zh`, `body_zh`) and
  stops printing the caption on the card.
- Gives spotlight cards a different brand colour each day, so neighbouring
  posts on the Instagram grid differ even when the seat repeats a template.

## Non-goals

- No change to who may publish. The founder gate in
  `2026-12-02-social-publish-approval-gate.md` stays as it is.
- No photographs, no generated images, and no pictures of children.
- No Instagram carousel. Only the first card is posted, as today.
- No change to `contracts/**`. Models, seat defaults and tool levels are
  untouched. Stronger models for the marketing seats are a red-zone proposal
  for the founder.
- No change to the live content settings. Pillars, voice and cadence are
  owner-only, and the console form for them is its own plan,
  `2026-12-02-content-plan-settings-form.md`. The values are in the campaign
  document.
- The licensed display face "Aero BC" is not added. Fredoka (OFL) stands in
  until the founder supplies a licence file for server use.

## Files

- `backend/lambda/admin/board_creative.py`: templates and layout.
- `backend/lambda/admin/board_creative_text.py` (new): fonts, mixed-script
  text, emphasis, and fitting a headline to its box.
- `backend/lambda/admin/board_creative_kit.py` (new): brand tokens and the
  drawn parts (plate, pill, chips, sticker, footer).
- `backend/lambda/admin/brand/brand.json`, `brand/logo-mark.png`,
  `brand/wordmark.png`, `brand/stickers/*.png`: brand assets from the
  company's own product repository. `brand/logo.png` is removed.
- `backend/lambda/admin/fonts/Fredoka-Variable.ttf`, `fonts/OFL-Fredoka.txt`.
- `backend/lambda/admin/board_content_brief.py` (new): the plan brief, the
  plan context with real listings, and the item checks.
- `backend/lambda/admin/board_content.py`: delegates the context, the checks
  and the card text to the new module. The file gets shorter.
- `backend/lambda/admin/board_content_pause.py`: `plan_brief` moves out.
- `backend/lambda/admin/board_tools_content.py`: the `fields` description
  names the card fields, and the tool says a refused item comes back.
- Tests: `test_board_creative.py`, `test_board_content_brief.py` (new), and
  the existing content tests.
- `scripts/file-length-allowlist.txt`: lower `board_content.py`.
- `docs/architecture/executive-board.md` §10.3 and the code map.
- `docs/marketing/2026-12-stanley-launch-campaign.md` (new, green): the
  launch campaign and the board inputs.

## Invariants this change preserves

- `board_creative.TEMPLATES`, `render_card` and `render_story` keep their
  names and arguments. Facebook cards stay 1080 by 1080 and stories 1080 by
  1920, PNG. Instagram feed cards become 1080 by 1350, the 4:5 shape the
  feed shows at full width. `wrap_text` and `_pick_font` had no caller
  outside the tests and are replaced by `board_creative_text.fit`.
- A card renders from any fields, including none. Unknown templates fall back
  to `spotlight`. A missing asset never raises.
- Nothing is published without the founder's approval. The checks only refuse
  items. They never publish, approve or schedule.
- Founder edits in the console are not blocked by the item checks.
- No new file is over the length ceiling, and no allow-listed file grows.
- No real personal data. The founder is "a Stanley parent" in every text.

## Done when

- `python3 -m unittest discover -p 'test_*.py'` passes in
  `backend/lambda/admin`.
- `python3 -m ruff check backend/lambda scripts` passes.
- `pre-commit run check-file-length --all-files`, `check-test-focus`,
  `check-pii` and `validate-agent-rules` pass.
- Before and after renders for every template, both sizes and both languages
  are attached to the pull request, for Stanley and Repulse Bay.

## Rollback

Revert the pull request. The calendar rows keep their fields. Cards already
rendered stay in S3 and are redrawn on the next render.

## Open questions

- Aero BC licence for server-side rendering: founder decision.
- Posting the Chinese card as a second carousel slide: a follow-up.
