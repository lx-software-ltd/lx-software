# Plan: Wait for the Instagram container before media_publish

**Status**: Implemented
**Zone**: yellow

## Goal

Instagram feed and story publishes wait until Graph reports `status_code=FINISHED` on the container, then call `media_publish`. A 9007 / 2207027 ("Media ID is not available") retries while the tool deadline still has room. The 122 card failed this morning because `_publish_ig` published the container the instant Graph returned a creation id.

## Non-goals

- Raising `toolCallTimeoutSlowSeconds` (red: `contracts/**`). The wait loop stops when four seconds remain on the op so `media_publish` can still run inside 25s.
- Changing the founder gate, IG daily cap, or caption-hash dedupe.
- Auto-retrying a `failed` calendar row. The founder still re-queues from Content when a publish dies after the wait.

## Files

- `board_ig_publish.py` (new) — `wait_ig_container` and `publish_ig_container`.
- `board_deadline.py` — `seconds_left()` so the wait can see the raw op budget (urllib's 0.5s floor would hide an expired deadline).
- `board_content.py` — `_publish_ig` calls the helper.
- `board_meta.py` — `op_propose_story` calls the helper.
- `test_board_ig_publish.py` (new), `test_board_content.py` — tests first: IN_PROGRESS then FINISHED; ERROR; 2207027 then success; FakeGraph GET returns FINISHED.
- `docs/architecture/executive-board.md` §10.3 — one clause on the wait.

## Invariants this change preserves

- Facebook still posts in one Graph call.
- No creation id still fails closed (no `media_publish`).
- `igPublishesPerDay` still increments only after a publish id.
- Founder approval still gates every Instagram post.
- Kill switches and the 25s slow-op timeout still bound the worker.

## Done when

- `cd backend/lambda/admin && python3 -m unittest test_board_ig_publish.py test_board_content.py test_board_publish_gate.py`
- `cd backend/lambda/admin && python3 -m unittest discover -p 'test_*.py'`
- `python3 -m ruff check backend/lambda/admin/board_ig_publish.py backend/lambda/admin/board_content.py backend/lambda/admin/board_meta.py backend/lambda/admin/board_deadline.py backend/lambda/admin/test_board_ig_publish.py backend/lambda/admin/test_board_content.py`

## Rollback

Revert the pull request. In-flight publishes go back to fire-and-forget `media_publish`. No data migration.

## Open questions

None. A longer wait needs a contract timeout bump; that is a later red-zone change if 25s still clips large images.
