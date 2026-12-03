# Plan: Competitor candidates are activity directories

**Status**: Implemented
**Zone**: yellow

## Goal

Weekly discovery may add a watch candidate only when the search hit reads as a catalogue of children's activities (a directory or marketplace). A studio, school, camp, or workshop stays off that list. A candidate already stored under an organiser name is not promoted to `competitor` on a second sighting.

## Non-goals

- Reclassifying watches already filed as `competitor`.
- Changing the owner Promote action, which may still set `kind` to `competitor`.
- Editing `contracts/board-staff.json` (red). The behaviour sentence lives in the architecture doc.

## Files

- `backend/lambda/admin/board_watch.py` — `looks_like_competitor`, skip on add, guard on promote.
- `backend/lambda/admin/test_board_intel.py` — directory titles still enter and promote; organiser titles do not.
- `docs/architecture/executive-board.md` — the discovery sentence.

## Invariants this change preserves

- Media round-ups and ignored hosts still never become candidates.
- A removed host stays suppressed.
- A catalogue title seen in two ISO weeks still promotes to `competitor`.
- The owner can still add or promote a watch by hand.

## Done when

`python3 -m unittest test_board_intel.DiscoverTests -v` in `backend/lambda/admin` passes. `python3 -m ruff check backend/lambda/admin/board_watch.py backend/lambda/admin/test_board_intel.py` passes.

The nine live candidate watches that fail `looks_like_competitor` are deleted with the board key, which also suppresses their hosts.

## Rollback

Revert the commit. Unsuppress the hosts with `DELETE /v1/partner/siutindei/board/watchlist/suppressed` if those organisers should be eligible again.

## Open questions

None. A title that names neither a catalogue nor an organiser stays off the list.
