# Plan: Match a reply to the language of the message

**Status**: Implemented
**Zone**: yellow

## Goal

An Instagram DM, a mail, a WhatsApp message, or a store review is answered in the language it arrived in. English stays English. Traditional Chinese stays Traditional. Simplified Chinese stays Simplified. A message with no clear language gets English.

## Non-goals

- Changing posts, ads, or catalog imports, which stay Traditional Chinese.
- Editing `contracts/**`.
- Rewriting a reply that was already sent.

## How

`board_hk.reply_language` reads the message. Chinese characters with more Simplified-only forms than Traditional-only forms are Simplified; other Chinese is Traditional. No Chinese, or more Latin letters than Chinese characters, is English. The triage brief names that language. The live seat briefs for the people who reply get the same rule through the staff API, so it applies before this code is deployed.

## Files

- `backend/lambda/admin/board_hk.py`
- `backend/lambda/admin/board_triage.py`
- `backend/lambda/admin/test_board_triage.py`
- `docs/architecture/executive-board.md` §9.1

## Invariants this change preserves

- A bounce or automated notice is still finished with the archive prefix and no reply.
- Posts, ads, and imports stay Traditional Chinese.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_triage` in `backend/lambda/admin`. `ruff check` on the touched modules. `pre-commit run check-file-length` on `board_triage.py` and `board_hk.py`.

## Rollback

Revert the commit. Seat briefs keep the reply-language sentence until an owner edits them.

## Open questions

None.
