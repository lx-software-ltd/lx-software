# Plan: Competitor candidates are activity directories

**Status**: Implemented
**Zone**: yellow

## Goal

Weekly discovery may add a watch candidate only when the search hit reads as a catalogue of children's activities (a directory or marketplace). A studio, school, camp, workshop, or centre stays off that list, including the plural forms. Organiser nouns are judged on the title. A snippet that mentions partner studios does not reject a catalogue, and "classes in Hong Kong" alone is not a catalogue signal.

Discovery stores the title and snippet that passed. A second sighting promotes that candidate when the stored text still passes, so a brand-only name or a bare host can still be promoted. `skippedNotCompetitor` counts each host once per run.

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
- A catalogue hit seen in two ISO weeks still promotes to `competitor`, including when the stored name is only a brand or a host.
- The owner can still add or promote a watch by hand.

## Done when

`python3 -m unittest test_board_intel.DiscoverTests -v` in `backend/lambda/admin` passes. `python3 -m ruff check backend/lambda/admin/board_watch.py backend/lambda/admin/test_board_intel.py` passes.

The nine live candidate watches that fail `looks_like_competitor` are deleted with the board key, which also suppresses their hosts.

## Rollback

Revert the commit. Unsuppress the hosts with `DELETE /v1/partner/siutindei/board/watchlist/suppressed` if those organisers should be eligible again. That call does not restore the deleted watch rows, their `seenWeeks`, or their page notes. The owner asked for those nine deletes in the task that opened this work.

## Open questions

None. A title that names neither a catalogue nor an organiser stays off the list.
