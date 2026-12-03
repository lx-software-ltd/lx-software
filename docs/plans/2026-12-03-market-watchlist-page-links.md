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
- No API, contract, or Lambda change. The before and after digests
  already on the change note are what the highlight compares.

## Follow-up

Change-note addresses open in a new tab, the same way as Pages and
Homepage. The before digest marks removed words in red and the after
digest marks added words in green. The comparison is the Siu Tin Dei
admin audit's shared prefix and suffix: only the differing middle is
marked, and a pure insertion or deletion marks the whole side.

## Files

- `apps/admin_web/src/components/board/BoardMarketSection.tsx`
- `apps/admin_web/src/components/board/BoardMarketSection.test.tsx`
- `apps/admin_web/src/lib/board/changeHighlight.ts`
- `apps/admin_web/src/lib/board/changeHighlight.test.ts`
- `apps/admin_web/e2e/mobile-smoke.spec.ts`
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
- `npm run dev:mock`, then on Market: open a watchlist page, a
  candidate homepage, and a change-note address in a new tab, and
  confirm a click on the address leaves the editor closed. Clicking
  the watch name still opens it. Opening a change note shows the
  removed words in red and the added words in green.

## Rollback

Revert the commit. The tables go back to plain text.

## Open questions

None. The founder asked for the same new-tab behaviour on watchlist
pages and candidate homepages.
