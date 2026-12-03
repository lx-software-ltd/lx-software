# Plan: Remove a closed content row

**Status**: Implemented
**Zone**: yellow, with the owner route in the API contract

## Goal

The owner JWT and a write-enabled `siutindei-board-full` key can delete a calendar row that is `vetoed`, or `published` with no live post id. A published row that still has a platform post id stays.

## Non-goals

- `write_blocked` stays as it is. `POST /content/{id}/delete-post` stays owner-only and still calls Meta.
- No console button.
- Idea, drafted, creative, scheduled, and failed rows stay.

## Files

- `board_content_remove.py` — one read, then a conditional delete.
- `board_content_http.py` — the content HTTP routes, including DELETE before the shared read.
- `board_routes.py` — calls that module. Formatted, and shorter than its allowlist entry.
- `board_content.py` — unchanged.
- `admin-api-routes.ts` and `docs/api/admin.yaml` — owner `DELETE /content/{id}` as its own route entry, so it is net-new and not mixed with the paired GET and PUT.
- Tests, `docs/architecture/executive-board.md` §10.3.

## Invariants this change preserves

- A published row with a real `platformPostId` stays, so delete-post and the readout can still see it.
- The delete condition matches that rule. A status change in between is refused.
- An ops-only key, a read-only key, and a key while writes are off cannot delete a row.
- `board_content.py` is not edited. `board_routes.py` is ruff-formatted and under its previous cap.

## Done when

- `python3 -m unittest test_board_content.py test_board_public.py test_board_public_api.py` in `backend/lambda/admin`.
- `python3 -m ruff check` on the edited Python files.
- `npm test` in `backend/infrastructure` for the route contract.
- `python3 scripts/check_openapi_routes.py`.

## Rollback

Revert the pull request. Rows already deleted are gone. No migration.

## Open questions

None.
