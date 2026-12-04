# Plan: Full-scope board decisions

**Status**: Implemented
**Zone**: yellow

## Goal

Keep the `/decisions` routes, and close the ways they step around the owner-only and delegate gates.

A `siutindei-board-full` key may add a catalog focus area and may accept or return a task. It may not approve a card, read `digestTo` without `siutindei-pii`, cancel a task, replace the focus list, or change micro-batch or auto-import. Those stay on the routes `write_blocked` already names. A key actor is labelled `key:`, so an accept does not skip the evidence check.

## Non-goals

- Editing `write_blocked`, `board_code.py`, or any other red path. No sign-off was given for a full-scope key to approve or to read `digestTo`.
- Dropping `key_actor_decision_problem`.
- Letting `siutindei-board-ops` call these routes.
- Turning catalog auto-import on, from any key route.

## Files

- `backend/lambda/admin/board_decisions.py` — refuse approve and cancel, add-only focus merge inside the settings retry, record key actions only.
- `backend/lambda/admin/board_public_api.py` — drop the `digestTo` exception on `GET …/decisions/review`.
- `backend/lambda/admin/board_staff_review.py` — label an `apikey:` actor as `key:`, not `owner:`.
- `backend/lambda/admin/test_board_decisions.py` — the public-API cases live here. `test_board_public_api.py` is unchanged.
- `docs/deployment/admin-website.md` and the code map in `docs/architecture/executive-board.md`.

## Invariants this change preserves

- `write_blocked` is unchanged. `POST …/approvals/{id}/approve` still returns `owner_only` for a full-scope key.
- A key actor still cannot approve. `board_decisions.approve` calls `key_actor_decision_problem` before `decide_approval`.
- Overview, `GET /tools`, and `GET …/decisions/review` blank `digestTo` unless the key has `siutindei-pii`.
- `POST …/settings/focus` stays the delegate route for micro-batch and `autoImport: false`.
- Adding a focus area keeps the areas already in force, including Stanley when none are stored, and a retry merges against the settings loaded for that attempt.
- A key accept does not set `bypass_unverified`. An owner accept still does.

## Done when

`python3 -m unittest test_board_decisions test_board_public_api test_board_delegate` in `backend/lambda/admin` passes, and `python3 -m ruff check` is clean on the touched modules. The decision tests call `decide_approval` and `owner_review` for real.

## Rollback

Remove the `decisions` dispatch and `board_decisions.py`, and restore the `owner:` label in `owner_review`. The owner-only routes are untouched.

## Open questions

None. A full-scope key approving cards, or reading `digestTo` without `siutindei-pii`, needs an explicit red-zone decision and a change inside `write_blocked` next to the delegate exception.
