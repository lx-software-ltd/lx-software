# Plan: Search Console read

**Status**: Implemented
**Zone**: red (contract and CDK parameter; the founder said yes)

## Goal

A read-only Search Console op on the existing `web` tool: clicks and impressions for the last seven days ending yesterday, and indexed pages from the sitemap. The scoreboard uses that cache. Until the site parameter is set, those rows stay "needs D5".

## Non-goals

- A new tool id, a new secret, or a new HTTP route.
- URL Inspection of individual pages.
- Search-click or indexed-page goals. A reading with no stored target says so.
- Deploying the stack.

## Files

- `contracts/board-tools.json` — the `web` description names Search Console.
- `backend/lambda/admin/board_search.py` — the read, the cache, and `web_search`.
- `backend/lambda/admin/board_web.py` — the service-account token also asks for `webmasters.readonly`.
- `backend/lambda/admin/board_cache.py` — hourly refresh.
- `backend/lambda/admin/board_scoreboard.py` — cached clicks and indexed pages.
- `backend/infrastructure` — `SiutindeiBoardSearchConsoleSite` (default empty) and `SEARCH_CONSOLE_SITE`.
- `backend/infrastructure/params/production.json` — `sc-domain:siutindei.com`.

## Invariants this change preserves

- The op is `read` on tool `web`. The same seat defaults apply. No hold.
- An empty or rejected site leaves the scoreboard on "needs D5".
- Zero clicks is a reading. A missing cache is unread, not zero.
- The Analytics service account is the credential. No second secret.
- Capped files do not grow.

## Done when

`python3 -m unittest test_board_search test_board_t8 test_board_scoreboard test_board_tools.TestLevels.test_registry_public_ops_snapshot` in `backend/lambda/admin` passes. `python3 scripts/check-contracts.py` passes. The CDK Jest guard still accepts the new `SiutindeiBoard*` parameter.

## Rollback

Revert the commit. An empty parameter is the previous behaviour. The cache row expires with the table item.

## Open questions

The Analytics service account must be a user on `sc-domain:siutindei.com` before the first live read succeeds. This change does not grant that.
