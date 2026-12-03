# Plan: Remove a closed content row

**Status**: Implemented
**Zone**: yellow

## Goal

A write-enabled `siutindei-board-full` key can delete a calendar row that is `published` or `vetoed`. The row leaves the content list. The Facebook or Instagram post is not touched.

## Non-goals

- `write_blocked` and the API Gateway route list stay as they are. Partner `DELETE /v1/partner/siutindei/board/{proxy+}` already reaches the Lambda. `POST /content/{id}/delete-post` stays owner-only.
- Idea, drafted, creative, scheduled, and failed rows stay. Sunday's plan still adds new rows.
- No console button. The admin JWT route does not advertise DELETE.

## Files

- `backend/lambda/admin/board_content.py` — `remove_item`.
- `backend/lambda/admin/board_routes.py` — `DELETE /content/{id}`.
- `backend/lambda/admin/test_board_content.py`, `test_board_public.py`, `test_board_public_api.py` — tests first.
- `docs/architecture/executive-board.md` §10.3.

## Invariants this change preserves

- Owner-only writes stay owner-only. An ops-only key, a read-only key, and a key while writes are off cannot delete a row.
- `delete-post` still calls Meta and marks the item vetoed. Row removal does not.
- File lengths of `board_content.py` and `board_routes.py` do not grow.

## Done when

- `python3 -m unittest test_board_content.py test_board_public.py test_board_public_api.py` in `backend/lambda/admin`.
- `python3 -m ruff check backend/lambda/admin/board_content.py backend/lambda/admin/board_routes.py backend/lambda/admin/test_board_content.py backend/lambda/admin/test_board_public.py backend/lambda/admin/test_board_public_api.py`.

## Rollback

Revert the pull request. Rows already deleted are gone. No migration.

## Open questions

None.
