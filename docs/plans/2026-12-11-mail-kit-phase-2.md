# Plan: Mail kit phase 2

**Status**: Done
**Zone**: yellow, and red for `scripts/cloudflare` (approved in chat on 11 December 2026)

## Goal

Send the lx-software internal notices through the mail kit. Subjects take
the catalogue shape. Display names are added. The body wording stays.
Before a message from a `siutindei.com` mailbox moves, a board ingest
test shows that a kit notice with `X-LX-Mail` and the new display name
is still filed as automatic mail.

The CI failure and recovery mails move in the same change. The Worker
keeps its own notice renderer. A shared fixture, rendered by the kit,
pins that renderer.

## Non-goals

- Customer mail (phase 3): newsletter, invoices, leads, outreach, board replies.
- A live send to Gmail, Apple Mail or Outlook.
- Copy changes beyond the template's own lines (severity, footer, subject).
- A new SES identity or a CDK environment variable. This stack is production
  unless `MAIL_ENVIRONMENT=staging`.

## Files

- `backend/lambda/admin/mail_outbound.py` — one send helper for the live notices.
- `backend/lambda/admin/linkedin_notice.py` — the four LinkedIn notices.
- `backend/lambda/admin/parse_notify.py` — statement parse result.
- `backend/lambda/admin/board_security_mail.py` — partner key notice.
- `backend/lambda/admin/board_review_mail.py` — daily review digest. The admin page stores the same HTML.
- `backend/lambda/admin/mail_selftest.py` — the self-test notice. A SES refusal is still shown to the owner. The send is not indexed.
- `backend/lambda/admin/mail_kit/ci_fixture.py` and `scripts/cloudflare/ci-notice-fixture.json` — the pin.
- `scripts/cloudflare/workflow-failure-mail.mjs` — failure and recovery notices.
- `docs/architecture/mail-standard.md` — the kit now has live internal senders.

## Invariants this change preserves

- `send` does not raise. The bare address is what SES sees. One log line: catalogue id, SES id, recipient count. The SES text is on the result for the self-test screen and is not logged.
- Internal mail outside production keeps its recipients and prefixes `[staging]`.
- Wording of each notice stays. The subject changes to the catalogue line. The error on a LinkedIn failure sits in a quote. Ingested statement lines sit in a section.
- The daily review HTML has no link. The page and the email are the same document.
- A kit notice from `hello@` or `board@` with `Auto-Submitted: auto-generated` is bulk inbound mail. A message with the new display name and `X-LX-Mail` but without that header is still treated as a person.
- The self-test is not written into the company mail index.
- Allowlisted files do not grow.

## Done when

`python3 -m unittest test_mail_kit_render test_mail_kit_envelope test_mail_kit_send test_mail_kit_samples test_mail_phase2 test_parse_notify test_linkedin test_board_mail test_board_review test_board_public_api test_board_audit_fixes test_board_dmarc` in `backend/lambda/admin`.

`node --test scripts/cloudflare/workflow-failure-mail.test.mjs`.

`python3 -m unittest discover -s scripts -p 'test_workflow_failure_mail.py'`.

`ruff check` on the touched Python, and the file-length, PII, test-focus and agent-rules hooks.

## Rollback

Revert the commit. Subjects and display names return to the previous senders. The kit stays.

## Review fixes

A bad recipient is a send result, so a LinkedIn or statement job does not
crash. A SES refusal logs the error code and not an address. A failed daily
review raises, so the schedule retries. Statement lines keep their old order.
The CI header does not invent a Message-ID. The worker clips a subject by
code point, and the fixture covers an apostrophe, a newline, and an emoji.

## Open questions

None. The owner approved the internal notices and the CI worker together.
