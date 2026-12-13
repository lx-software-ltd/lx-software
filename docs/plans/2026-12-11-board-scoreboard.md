# Plan: The scoreboard the stand-up reads

**Status**: Implemented
**Zone**: yellow

## Goal

D1 from the phase 3 order. Every context pack and the fact sheet open with
target, actual and pace for the numbers the board can already read. Search
clicks and sitemap URLs are rows that say "needs D5". The sitemap row counts URLs submitted, not pages Google has indexed. No new visitor target.

## Non-goals

- D5, D6, D7, D8, D4, D2, D3 and D9.
- A settings form for new targets. Qualified partnerships keep the existing
  weekly field. Founder minutes keep the existing weekly cap. Any other
  target stays unset until a later settings change.
- Replacing the launch-listing constant still used by the progress page.

## Files

- `backend/lambda/admin/board_scoreboard.py` — the rows, the pace, the text.
- `backend/lambda/admin/board_context.py` — first block of the pack.
- `backend/lambda/admin/board_factsheet.py` — the same text on the sheet.
- `backend/lambda/admin/board_sheet.py` — print it under the sheet heading.
- `backend/lambda/admin/board_review.py` and `board_review_gate.py` — the
  daily review stores the rows. Asks stay first in the digest.
- `apps/admin_web` review panel — the table above the asks.
- `docs/architecture/executive-board.md` — one sentence in the code map.

## Invariants this change preserves

- A missing reading is "unread", not zero. A sessions cache with no totals
  is missing. A conversions cache without `keyEvents` is missing.
- The digest still lists open asks first. The scoreboard follows, under its
  own heading.
- Settings defaults stay as they are. A blank goal is not filled with 2,000
  visitors or any other number from the brief.
- Founder minutes are the weekly cap. Room left, or over the cap. Finished
  work is counted from `doneAt` and from repeating history, the same way the
  calendar counts a finished week.
- Qualified partnerships are prospects whose `qualifiedAt` falls in this
  Hong Kong week.
- Posts and reach are the last 7 days. Facebook reach is `post_media_view`.
- Listings come from the catalog cache. A cold cache is unread. The
  scoreboard does not query the product database.
- The first reading of a Hong Kong day is the one kept until tomorrow.
- `settings.goals` survives a reload. Completeness is a fraction from 0 to 1.
  There is still no settings form for it.

## Done when

- The rendered pack and the fact sheet contain target, actual and pace.
- Search rows say "needs D5".
- A sessions row with no stored target says "no target".
- The review page shows the table.

`python3 -m unittest test_board_scoreboard` in `backend/lambda/admin`.
`npm run test:unit` in `apps/admin_web` for the panel. The mock review page
shows the table.

## Rollback

Revert the commit. The daily cache row expires on its own.

## Open questions

- Whether completeness should have a target. Left unset.
