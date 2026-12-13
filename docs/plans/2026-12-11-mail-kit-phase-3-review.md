# Plan: Mail kit phase 3 review fixes

**Status**: Ready
**Zone**: yellow

## Goal

Fix the phase 3 review findings on lx-software customer mail. A one-line
board reply sends. Outreach subjects lose `[]!`. A newsletter issue
records progress after each recipient. Indexing a sent copy does not
raise. The confirm names the subscriber and keeps the old purpose
wording. A reminder says the invoice is due. The security sender has
no Reply-To. The staging inbox is not added to the suppress list.

## Non-goals

- Evolve Sprouts.
- A new SES identity or a contract change. The tool still accepts a
  200-character subject. The preview shows the 120-character line that
  actually sends.
- Restoring `X-Siutindei-Prospect`. Bounce handling reads the
  `prospectId` tag. Nothing in this repo reads that MIME header.

## Files

- `backend/lambda/admin/board_letter.py`
- `backend/lambda/admin/board_mail.py`
- `backend/lambda/admin/outreach_mail.py`
- `backend/lambda/admin/newsletter_mail.py`
- `backend/lambda/admin/board_newsletter.py`
- `backend/lambda/admin/mail_outbound.py`
- `backend/lambda/admin/mail_kit/build.py`
- `backend/lambda/admin/billing_mail.py`
- `backend/lambda/admin/leads_mail.py`
- `backend/lambda/admin/board_meta.py`
- `backend/lambda/admin/board_tools_meta.py`
- `backend/lambda/admin/board_receivables.py`
- `backend/lambda/admin/board_outreach.py`
- `docs/architecture/mail-catalogue.md`
- Tests named in Done when.

## Invariants this change preserves

- `submit` does not raise. `deliver` does not raise, including when
  the outbound index write fails. A failed board reply still raises
  `MailError` from `send_plan`.
- SES receives the bare From address.
- Allowlisted files do not grow.
- Newsletter issues keep an unsubscribe link. Outreach keeps
  `List-Unsubscribe`, the breaker, the daily cap, and suppression.

## Done when

`AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_mail_phase3 test_mail_kit_envelope test_board_newsletter test_board_mail test_board_outreach` in `backend/lambda/admin` passes.

`python3 -m mypy --ignore-missing-imports test_mail_phase3.py` passes.
`sha256sum -c mail_kit/SHA256SUMS` passes after `build.py` changes.

## Rollback

Revert the commits. Customer mail returns to the phase 3 senders.

## Open questions

None.
