# Plan: Partner key mail from security@

**Status**: Landed in this change
**Zone**: red

The mailer is yellow. The SES identity and the send grant are infrastructure, which is red. The sender change does not work without them. The follow-up that switches the identity to the address `security@lx-software.com` was requested in chat on 2026-12-10.

## Goal

The `Partner key used` mail is sent from `security@lx-software.com` with display name `LX Software Security`, through `board_mail.send_plan`. Evolvesprouts, siutindei, findingalpha, and the Siu Tin Dei board all use this one mailer. The SES identity is that address, with MAIL FROM `mail.lx-software.com`. Workflow-failure mail keeps `CI@lx-software.com` and uses display name `LX Software CI`.

## Non-goals

- Changing the workflow-failure address. That stays `CI@lx-software.com` on Cloudflare Email Sending. Its display name is `LX Software CI`. The worker source sets that name. `publish-workflow-failure-mail.py apply` was not run, so the live worker is unchanged and the display name has not been checked against the Cloudflare `send_email` binding.
- A domain identity for `lx-software.com`.
- Letting board replies, newsletters, or outreach send from `security@lx-software.com`.
- Sending the mail from a product stack.
- Treating `lx-software.com` as a DMARC known sender. Board reports are for `siutindei.com`.

## Files

- `contracts/admin-domains.json`
- `backend/lambda/admin/board_mail.py`
- `backend/lambda/admin/board_public_api.py`
- `backend/lambda/admin/test_board_mail.py`
- `backend/lambda/admin/test_board_public_api.py`
- `backend/infrastructure/lib/ses-send.ts`
- `backend/infrastructure/lib/inbound-mail-rules.ts`
- `backend/infrastructure/lib/inbound-mail.ts`
- `backend/infrastructure/lib/admin-outputs.ts`
- `backend/infrastructure/test/lxsoftware-stack.test.ts`
- `scripts/sync-ses-sending-dns.py`
- `scripts/test_sync_ses_sending_dns.py`
- `docs/deployment/admin-website.md`
- `docs/deployment/workflow-failure-mail.md`
- `scripts/cloudflare/workflow-failure-mail.mjs`
- `scripts/cloudflare/workflow-failure-mail.test.mjs`

## Invariants this change preserves

- A partner request still succeeds when mail is off, `digestTo` is empty, or SES refuses the send.
- A refused send writes `board_mail_send_failed` with the SES resource ARN before `public_api_notify_failed` cuts the error to 200 characters.
- Board replies, newsletters, and outreach stay on their current domains.
- The plaintext key is not mailed.
- The quiet window stays one mail per product, key, and kind per 10 minutes.
- The IAM grant is on the admin Lambda role and allows `From` `security@lx-software.com`. `send_plan` accepts that address only when `sent_by` is `partner-key`.

## Done when

`python3 -m unittest test_board_mail.py test_board_public_api.py` in `backend/lambda/admin` shows the SES From address `security@lx-software.com`, display name `LX Software Security`, a non-partner send refused, and `board_mail_send_failed` carrying the SES resource ARN. `python3 -m unittest test_sync_ses_sending_dns.py` in `scripts` shows an address identity publishing MAIL FROM records and `--retry` skipping DKIM. `npm test` and `npm run build` in `backend/infrastructure` show one exact-address send grant and the address identity, with no DKIM outputs for it.

## Rollback

Revert the commit and deploy. CloudFormation deletes `LxSoftwareSecuritySendingIdentity` because it leaves the template. The MAIL FROM MX and SPF records on `mail.lx-software.com` stay in Cloudflare until removed by hand. This identity has no DKIM CNAMEs.

## Open questions

Create the `security@lx-software.com` mailbox in iCloud before the first deploy. Production has `SiutindeiBoardMailSendingEnabled` set to `true`, so that deploy creates the identity and SES sends the verification message immediately. The link expires 24 hours after it is sent. If the mailbox does not exist, the message bounces; resend it from the SES identity page once the mailbox exists, or delete the identity and deploy again. The zone MX is iCloud, and this repository does not route that mailbox. Sends fail until the link is opened. If that address identity was already created by hand in SES, CloudFormation create fails and the deploy rolls back. This environment has no AWS credentials, so `aws sesv2 list-email-identities` was not run. MAIL FROM on an address identity is what the SES API documents (the MAIL FROM domain must be a subdomain of the identity) and what the template test asserts; it has not been exercised in the live account. MAIL FROM records are published with `scripts/sync-ses-sending-dns.py --domain security@lx-software.com --zone lx-software.com` after confirming `mail.lx-software.com` has no MX or TXT. DKIM is `amazonses.com`. `_dmarc.lx-software.com` is `v=DMARC1; p=none` (checked 2026-12-10), so a DMARC failure is not a reject. A forwarder that rewrites the envelope fails DMARC. The CI display name has not been published: `publish-workflow-failure-mail.py apply` was not run.
