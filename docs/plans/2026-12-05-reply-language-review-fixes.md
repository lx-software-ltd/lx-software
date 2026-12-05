# Plan: Fix reply-language review findings

**Status**: Implemented
**Zone**: yellow

## Goal

A mixed Cantonese and English message, a Chinese email with an English signature or a quoted reply, and a later message in another language each get the reply language the reviewer described.

## Non-goals

- Editing the live seat briefs again. The text already saved is quoted in the pull request.
- Changing posts, ads, or catalog imports.

## How

`reply_language` reads only the new part of a message. Chinese is chosen when there are at least three Chinese characters, including the Hong Kong extension block, or when there are Chinese characters and no more Latin words than characters. `里`, `后`, `松` and `云` are not Simplified markers. Mail uses the snippet when the body is empty, and a review uses its title, the same fallbacks as triage. A later message replaces the language sentence on the open task, including a catalog task for a known organisation.

## Files

- `backend/lambda/admin/board_hk.py`
- `backend/lambda/admin/board_triage.py`
- `backend/lambda/admin/board_meta_triage.py`
- `backend/lambda/admin/test_board_triage.py`
- `docs/architecture/executive-board.md` §9.1

## Invariants this change preserves

- A bounce or automated notice still finishes with the archive prefix and no reply.
- Posts, ads, and imports stay Traditional Chinese.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_board_triage test_board_meta_inbox test_board_meta_inbox_fixes` in `backend/lambda/admin`. `ruff check` on the touched modules. `pre-commit run check-file-length` on them. `board_triage.py` stays under 490 lines.

## Rollback

Revert the commit. The three live seat briefs are unchanged by this commit.

## Open questions

None.
