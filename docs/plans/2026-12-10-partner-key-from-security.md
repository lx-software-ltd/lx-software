# Plan: Partner key mail from security@

**Status**: Landed in this change
**Zone**: red

The mailer is yellow. The SES identity and the send grant are infrastructure, which is red. The sender change does not work without them.

## Goal

The `Partner key used` mail is sent from `security@lx-software.com` with display name `LX Software Security`. Evolvesprouts, siutindei, findingalpha, and the Siu Tin Dei board all use this one mailer. Workflow-failure mail keeps `CI@lx-software.com` and uses display name `LX Software CI`.

## Non-goals

- Changing the workflow-failure address. That stays `CI@lx-software.com` on Cloudflare Email Sending. Its display name is `LX Software CI`.
- Letting the board mail tools send from `lx-software.com`.
- Sending the mail from a product stack.

## Files

- `backend/lambda/admin/partner_key_mail.py`
- `backend/lambda/admin/board_public_api.py`
- `backend/lambda/admin/board_dmarc.py`
- `backend/lambda/admin/test_partner_key_mail.py`
- `backend/lambda/admin/test_board_public_api.py`
- `backend/lambda/admin/test_board_dmarc.py`
- `scripts/file-length-allowlist.txt`
- `backend/infrastructure/lib/ses-send.ts`
- `backend/infrastructure/lib/inbound-mail-rules.ts`
- `backend/infrastructure/lib/inbound-mail.ts`
- `backend/infrastructure/lib/admin-outputs.ts`
- `backend/infrastructure/test/lxsoftware-stack.test.ts`
- `docs/deployment/admin-website.md`
- `docs/deployment/workflow-failure-mail.md`
- `scripts/cloudflare/workflow-failure-mail.mjs`
- `scripts/cloudflare/workflow-failure-mail.test.mjs`

## Invariants this change preserves

- A partner request still succeeds when mail is off, `digestTo` is empty, or SES refuses the send.
- Board replies, newsletters, and outreach stay on their current domains.
- The plaintext key is not mailed.
- The quiet window stays one mail per product, key, and kind per 10 minutes.

## Done when

`python3 -m unittest test_partner_key_mail.py test_board_public_api.py test_board_dmarc.py -v` in `backend/lambda/admin` shows the SES From address `security@lx-software.com`, a non-partner send refused, and `lx-software.com` as a known DMARC sender. `npm test` and `npm run build` in `backend/infrastructure` show one exact-address send grant and the `lx-software.com` identity.

## Rollback

Revert the commit. The extra SES identity can stay; nothing else sends from it.

## Open questions

SES accepts the new From only after the `lx-software.com` DKIM CNAMEs and the `mail.lx-software.com` MAIL FROM records are published. Until then the send fails open.
