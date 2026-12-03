# Plan: Clickable market page links

**Status**: Implemented
**Zone**: yellow

## Goal

On the Siu Tin Dei board Market tab, a watchlist Pages address and a
candidate Homepage address open that page in a new tab. A click on the
address does not also open the watch editor. The same address stays
available under the name on a phone, where those columns are hidden.

## Non-goals

- No change to which addresses are stored, crawled, or shown. The
  watchlist still shows the first two addresses.
- No link for a value that is not an `http` or `https` URL.
- Change notes stay plain text. This change is the Pages and Homepage
  columns.
- No API, contract, or Lambda change.

## Files

- `apps/admin_web/src/components/board/BoardMarketSection.tsx`
- `apps/admin_web/src/components/board/BoardMarketSection.test.tsx`
- `docs/plans/2026-12-03-market-watchlist-page-links.md`
- `docs/plans/README.md`

## Invariants this change preserves

- One open watch editor, still keyed by the `watch` query parameter.
- Selecting text in the row does not toggle it.
- Row actions stay in the kebab menu.
- Candidate rows stay a list with Promote and Ignore. They do not grow
  an editor.

## Done when

- `npm run test:unit -- src/components/board/BoardMarketSection.test.tsx`
  and `npm run lint` in `apps/admin_web`.
- `npm run dev:mock`, then on Market: open a watchlist page and a
  candidate homepage in a new tab, and confirm a click on the address
  leaves the editor closed. Clicking the watch name still opens it.

## Rollback

Revert the commit. The tables go back to plain text.

## Open questions

None. The founder asked for the same new-tab behaviour on watchlist
pages and candidate homepages.
