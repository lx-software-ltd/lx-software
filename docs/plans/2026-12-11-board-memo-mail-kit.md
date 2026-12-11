# Plan: Keep the memo sender out of the mail kit import list

**Status**: Implemented
**Zone**: yellow

## Goal

CI `test_nothing_outside_the_kit_imports_it` fails because `board_memo.py`
builds the optional memo mail with `mail_kit`. Move that send onto
`board_review_mail.py`, which is already an allowed adapter.

## Non-goals

- Changing who gets 07:30 mail, or turning `memoMail` on by default.
- A new catalogue id. The memo keeps `lx.board.daily-review`.
- Allowlisting `board_memo.py`.

## Files

- `backend/lambda/admin/board_review_mail.py` — `send_memo`.
- `backend/lambda/admin/board_memo.py` — compile and route; no `mail_kit`.
- `backend/lambda/admin/test_board_memo.py`, `test_mail_phase2.py`.

## Invariants this change preserves

- 07:30 mail is the digest until `phase2.memoMail` is on.
- Only the listed mail adapters import `mail_kit`.
- Memo mail still uses the board from-address and the digest catalogue id.

## Done when

`python3 -m unittest test_mail_kit_samples.TestSamples.test_nothing_outside_the_kit_imports_it test_board_memo test_mail_phase2.TestKitIngest.test_memo_send_is_indexed_and_not_archived` in `backend/lambda/admin` passes.

## Rollback

Revert the commit. Memo mail is off by default, so live 07:30 mail is unchanged.

## Open questions

None.
