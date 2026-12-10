# Plan: Board phase 1 — fix what is broken

**Status**: Implemented
**Zone**: yellow

Phase 1 of the board-that-drives programme in pull request 811. Packages B1 to B8. No contract edit, no setting default change, no safety rail removed.

## Goal

Make the board's current output trustworthy: positions parse, post reach can be read, the digest is readable, a long brief warns before the pack drops its end, chat does not show a reasoning trace, unknown listing ids are refused, repeated actions are not opened again, and the shared one-line product description matches the directory.

## Non-goals

- Phases 0, 2, 3 and 4. No fact sheet, memo, scoreboard, strategy memory, or decision-rights table.
- Changing `parse_json_object_text` for other callers.
- Rewriting persona mandates in `contracts/executive-board.json` (package E1, red).
- Turning the evening stand-up off or changing tool levels (phase 0, owner settings).

## Files

- `backend/lambda/admin/board_meeting_positions.py` — new. Accept a top-level array and `{"positions": [...]}`. Ask once more on a bad reply, then store "No position."
- `backend/lambda/admin/board_meeting.py` — call that parser from the positions phase. The file is at its length ceiling, so `normalize_positions` moves out.
- `backend/lambda/admin/board_content_insights.py` — new. Facebook `post_media_view`; Instagram `views`, `reach`, and `saved` (stories omit `saved`, which fails the whole call). A failed read is a config gap and is not scored as zero.
- `backend/lambda/admin/board_content.py` — call the insights helper. Must not grow.
- `backend/lambda/admin/board_review.py` — two-decimal spend, no raw JSON preview, clip on a sentence. Must not grow.
- `backend/lambda/admin/board_context.py` — brief save view (rendered vs omitted characters) and a dismissed-action line in the pack.
- `backend/lambda/admin/board_personas.py` — directory one-liner; re-export the brief view so the route file does not grow.
- `backend/lambda/admin/board_routes.py` — attach the brief view on save and overview. Must not grow.
- `backend/lambda/admin/board_chat.py` — if the reply's content is empty and the text came from the reasoning field, ask once and do not store the trace. The 7 December policy left this path open on purpose.
- `backend/lambda/admin/board_actions.py` — drop a minutes action whose normalised title matches one done or dismissed in the last 14 days. An open match is still reaffirmed, not duplicated.
- `backend/lambda/admin/board_product.py`, `board_tools_product.py` — `product_flag_listing` validate refuses an id that is not in `v_board_activities`.
- `backend/lambda/siutindei_schema/receivables.sql` and `scripts/siutindei/receivables.sql` — the view and its grant. The two copies stay identical.
- `apps/admin_web/src/components/board/BoardBriefEditor.tsx` and `src/lib/board/briefPack.ts` — show how much of an over-long brief the board will see.
- `docs/architecture/executive-board.md` — describe each fix as built.
- Tests in the existing `test_board*.py` modules, plus a brief-editor unit test.

## Invariants this change preserves

- No model call on an HTTP request. The position retry and the chat retry run inside the meeting phase and the chat worker.
- `parse_json_object_text` still requires an object for every other caller.
- Holds, breakers, budgets, the publish gate, and the owner-only list stay.
- A brief longer than 12,000 characters is still saved. The pack still renders the first 12,000.
- An open action with the same title is reaffirmed, as today. Only a recent done or dismissed title is dropped.
- A listing flag for an id the view returns still writes an action and does not change the catalog.
- Defaults of settings stay today's behaviour.

## Done when

- A stand-up whose members reply with a JSON array keeps every proposed action. A reply that still does not parse after one retry is stored as "No position." and the transcript does not contain the raw JSON.
- A published post's readout asks for current Graph metrics. A 400 is a config gap. The readout does not rank posts or call `meta_boost_post`. See `2026-12-10-board-phase-1-review.md`.
- Digest spend is two decimal places, a preview object is not dumped as JSON, and a clipped line ends on a sentence when one fits.
- Saving a brief longer than 12,000 characters returns a warning and the editor shows how many characters the board will see.
- A chat completion with empty content and a reasoning field is asked once; the stored reply is not that trace.
- `product_flag_listing` for an unknown id returns an error and creates no approval.
- A minutes action whose normalised title matches one dismissed in the last 14 days is not created, and the next context pack says it was dismissed.
- The shared preamble describes a free directory with no app and no booking.
- `python3 -m unittest` for the touched modules, `ruff check` on the touched Python, the file-length hook (lowered where a listed file shrank), and `npm run test:unit` for the brief editor. The brief warning is exercised in the mock console.

## Rollback

Revert the commit. The new view is unused if the code is reverted; drop it with `DROP VIEW IF EXISTS v_board_activities` only if the grant must be removed.

## Open questions

None. The 7 December reasoning policy does not close B5: chat still receives the reasoning field when content is empty. Facebook post reach is `post_media_view` (Page insights, 15 November 2025). Instagram media reach is `views` and `reach`; `impressions` was removed on 21 April 2025. Stories do not accept `saved`.
