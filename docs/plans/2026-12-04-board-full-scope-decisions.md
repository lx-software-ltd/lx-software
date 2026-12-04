# Plan: Full-scope board decisions

**Status**: Implemented
**Zone**: yellow

## Goal

Give a `siutindei-board-full` write key four routes that are not on the owner-only list, so the founder can approve a card, read the digest address, set catalog focus, and accept, return, or cancel a task without `siutindei-board-delegate` or `siutindei-pii`.

## Non-goals

- Editing `write_blocked` or any other red path.
- Letting `siutindei-board-ops` call these routes.
- Turning catalog auto-import on.
- Changing `POST …/approvals/{id}/approve`, which stays owner-only.

## Files

- `backend/lambda/admin/board_decisions.py` — the four handlers.
- `backend/lambda/admin/board_routes.py` — one dispatch line.
- `backend/lambda/admin/board_public_api.py` — keep `digestTo` on `GET …/decisions/review` only.
- `backend/lambda/admin/test_board_decisions.py` and `test_board_public_api.py`.
- `docs/deployment/admin-website.md` and the code map in `docs/architecture/executive-board.md`.

## Invariants this change preserves

- `write_blocked` is unchanged. `POST …/approvals/{id}/approve` still returns `owner_only` for a full-scope key.
- A key actor still cannot approve through that older route (`key_actor_decision_problem`).
- Overview and `GET /tools` still blank `digestTo` unless the key has `siutindei-pii`.
- `autoImport` can be set only to false.
- Adding a focus area keeps the areas already in force, including the Stanley default when the key is absent.

## Done when

`python3 -m unittest test_board_decisions test_board_public_api` in `backend/lambda/admin` passes, and `python3 -m ruff check` is clean on the touched modules.

## Rollback

Remove the `decisions` dispatch and `board_decisions.py`. The owner-only routes are untouched.

## Open questions

None. Live approve and the Repulse Bay focus write wait until this Lambda is deployed. The current key can already turn micro-batch on and accept, return, or cancel tasks.
