# Plan: Mail kit phase 3 (lx-software customer)

**Status**: Ready
**Zone**: yellow

## Goal

Send lx-software customer mail through the mail kit: newsletter
confirm and issue, invoices and reminders, parent confirm and provider
lead, outreach, and board replies. Subjects follow the catalogue.
Display names and Reply-To follow the standard. Evolve Sprouts stays
out. Siu Tin Dei ticket mail and Finding Alpha brief and job-failed
mail move in their own repositories.

## Non-goals

- Evolve Sprouts (phase 5).
- Siu Tin Dei sign-in (`backend/src/app/auth`, red in that repo).
- Finding Alpha `breakers.py` (red).
- CDK, contracts, and a new SES identity.
- Copy changes beyond the catalogue subject, the display name, the
  Reply-To, the template footer, and the Siu Tin Dei sign-off.

## Files

- `backend/lambda/admin/mail_kit/send.py` — `submit` takes staging,
  the configuration set, and tags.
- `backend/lambda/admin/mail_outbound.py` — the same, plus
  `MAIL_STAGING_TO`.
- `backend/lambda/admin/newsletter_mail.py` — confirm and issue.
- `backend/lambda/admin/billing_mail.py` — invoice and reminder.
- `backend/lambda/admin/leads_mail.py` — parent confirm and provider lead.
- `backend/lambda/admin/board_letter.py` — board reply, new mail, forward.
- `backend/lambda/admin/board_newsletter.py`, `board_receivables.py`,
  `board_meta.py`, `board_outreach.py`, `board_mail.py`,
  `board_sequences.py`, `board_templates.py` — call those helpers.
- `docs/architecture/mail-standard.md` — customer mail on this stack
  now sends through the kit. Evolve Sprouts does not.

## Invariants this change preserves

- `submit` does not raise. A failed board reply still raises
  `MailError` with the SES code, so the seat sees it.
- SES receives the bare From address. One log line: catalogue id, SES
  id, recipient count. Never an address.
- Staging (`MAIL_ENVIRONMENT=staging`) prefixes `[staging]`. Customer
  mail goes to `MAIL_STAGING_TO` or is skipped. Internal mail keeps
  its recipients. The staging copy drops Cc and unsubscribe.
- A newsletter still needs an unsubscribe link. Outreach still has
  `List-Unsubscribe`, the breaker, the daily cap, and suppression.
- Allowlisted files do not grow.
- Board ingest still files automatic mail. A kit letter from `hello@`
  or `board@` with `X-LX-Mail` is still a person unless
  `Auto-Submitted` says otherwise. Outreach is automatic.

## Done when

- `AWS_DEFAULT_REGION=ap-southeast-1 python3 -m unittest test_mail_phase3 test_board_newsletter test_board_outreach test_board_mail test_board_receivables test_board_meta` in `backend/lambda/admin` passes.
- `ruff check` and `mypy --ignore-missing-imports --follow-imports=silent` on the touched modules pass.
- `pre-commit run check-file-length`, `check-pii`, `check-test-focus`, `validate-agent-rules` pass.

## Rollback

Revert the commit. Customer mail returns to the previous senders. The
kit stays.

## Open questions

None. The owner asked to move lx-software, siutindei, and findingalpha,
and to keep evolvesprouts out. Sign-in and breakers stay on their red
paths.
