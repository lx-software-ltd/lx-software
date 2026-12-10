# Plan: Board phase 1 review fixes

**Status**: Implemented
**Zone**: yellow

## Goal

Stop the weekly readout from spending, and correct the phase 1 parsers that drop a plain-text preview, retry without the work already done, or treat an empty position list as success.

## Non-goals

- Setting the live Meta ads caps. The readout must not call `meta_boost_post` at all.
- Changing the listing grant, widening duplicate-title matching, or calling the live Graph API. Those stay as recorded in the programme plan.
- A second tool loop on a position or chat retry.

## Files

- `backend/lambda/admin/board_content_insights.py` — no automatic boost. Do not copy a view count into `reach`. Clear `content:insights` only when every post read succeeded.
- `backend/lambda/admin/board_review_clip.py` — new. Keep plain text, drop raw JSON, and do not cut on a decimal point, an abbreviation, or a web address.
- `backend/lambda/admin/board_review.py` — call that helper. Must not grow.
- `backend/lambda/admin/board_meeting_positions.py` — an empty list or an array of strings is a failed parse. The retry is one completion, shows the bad reply, and has no tools.
- `backend/lambda/admin/board_tools_core.py` and `board_tools.py` — remember the tool transcript for the chat retry. `board_tools.py` must not grow.
- `backend/lambda/admin/board_chat.py` — the reasoning retry uses that transcript and does not call tools again.
- `docs/architecture/executive-board.md` — the readout no longer boosts.

## Invariants this change preserves

- No model call on an HTTP request.
- `meta_boost_post` stays registered. A person can still propose a boost. The weekly readout does not.
- Holds, breakers, budgets, and the publish gate stay.
- `parse_json_object_text` is unchanged.
- A position retry does not repeat the member's tool calls.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board.TestNormalizers.test_position_parser_accepts_an_array_and_a_positions_key test_board.TestMeetings.test_a_position_retry_shows_the_bad_reply_without_tools test_board.TestChat.test_a_reasoning_trace_is_dropped_and_asked_again test_board.TestChat.test_a_reasoning_retry_keeps_the_tool_results test_board_review.ReviewCompileTests.test_digest_rounds_money_and_does_not_dump_json test_board_content.ContentTests.test_assisted_and_readout_boost test_board_content.ContentTests.test_a_failed_readout_is_a_gap_and_not_the_best_post test_board_content.ContentTests.test_one_failed_read_keeps_the_gap -v` in `backend/lambda/admin`.

`python3 -m ruff check` on the touched modules. `pre-commit run check-file-length` on the touched files. `board_review.py` and `board_tools.py` stay at or under their allowances.

## Rollback

Revert the commit. The readout returns to boosting the highest stored number.

## Open questions

None. The listing grant, exact-title drops, and the unverified live Graph read stay as written in the programme plan.
