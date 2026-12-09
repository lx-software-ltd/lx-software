# Plan: Partner key use mail

**Status**: The sender and the forwarder are in this change. Each product reports into the forwarder.
**Zone**: yellow for the mailer. The invoke is infrastructure, approved for this report.

## Goal

One email when a partner key is used. It is the mail already sent for a Siu Tin Dei board partner key: `hello@` to `settings.review.digestTo`, through `board_mail.send_plan`. The subject is `Partner key used`. The same key sends at most one mail in any 10-minute window, including writes and a different path or address.

## Non-goals

- Renaming the authorizer, the mint script, the `lxpk_` prefix, or the scope names.
- Mailing a missing or unknown key. Those requests have no key id.
- A second mailbox or a second sender.
- Putting the mailer in `lx-software-ltd/actions`. That repository is composite CI. It deploys nothing, and a workflow cannot see a live API request.

## Why one sender

The mail already has one implementation, `notify_key_use` in `backend/lambda/admin/board_public_api.py`. Copying it into each product would fork the subject, the recipient, and the quiet window.

`findingalpha` can send with SES, but that is a different From and a different mailbox. `evolvesprouts` and `siutindei` have no SES send. The mail the owner already receives is this function.

Other products report a use into the same function. They do not copy it. The internal event stays `public_api_key_notify`, so the existing authorizer payload still works. The event may set `product`. This API defaults that field to `lx-software`.

## This change

- Subject `Partner key used`. The first line is `A partner key was used (<kind>).`
- The body adds `product`. A newline in that field is folded into the same line.
- The claim row is keyed by product, kind, and key id. `allowed`, `write`, and `denied` each have their own window. The same id in two products does not share a window. Path class and source IP stay on the row as attributes of the use that sent.
- The quiet window is 600 seconds. A use of the same kind 10 minutes after the sent mail may send again. A use one second earlier does not.
- A write or a denial still mails when the last mail for that key was a read.
- The plaintext key is not a field. The mail names `keyId`.
- Mail still fails open. An empty `digestTo`, or sending switched off, leaves the request successful.
- The authorizer is unchanged. Denied known keys (revoked, expired, CIDR) already enqueue `public_api_key_notify`, and that path uses this function.

The hook for a successful use stays in the request handler. The authorizer result is cached, so a cache hit would hide later uses.

## Other products

Each product reports a use to `PartnerKeyNotifyFn`. That function's name is `lxsoftware-partner-key-notify`. It accepts only `findingalpha`, `evolvesprouts`, and `siutindei`, builds `public_api_key_notify`, and invokes `AdminApiFn`. A product role can invoke only the forwarder, so it cannot start a board worker. The products invoke that name in their own account and region. Until the function exists, the report fails open and the partner request still succeeds. Replacing the function keeps the name, so a product does not need a redeploy to follow it.

The four stacks are separate CDK apps. This invoke assumes they share one account and one region, which is the single-invoice layout in the AWS bill section of `docs/deployment/admin-website.md`. This change does not read account ids. A product stack in another account or region looks for the function there, fails the invoke, and the request still succeeds.

Each product container skips another report of the same key and kind for 60 seconds. A different kind still reports. The Lambda client is created once per container, and the invoke uses standard retry mode with one attempt. The mailer then keeps one mail per product, key, and kind per 10 minutes.

The report fields, which the forwarder copies and the mailer reads, are `keyId`, `label`, `scopes`, `reason`, `sourceIp`, `path`, `pathClass`, `method`, `kind`, `product`, `userAgent`, and `requestId`. `kind` is `allowed`, `write`, or `denied`. The forwarder sets `internal` to `public_api_key_notify` and rebuilds `requestContext`. The payload does not carry the bearer token.

The hook stays in the request handler and reports the finished HTTP status. The authorizer result is cached, so a cache hit would hide later uses. `siutindei` `backend/src/app/auth/**` stays untouched.

A key rejected by a product authorizer (revoked, expired, or outside the CIDR list) never reaches that handler, so those three products do not mail for it. This API still mails, because its authorizer enqueues the same event. The follow-up is `docs/plans/2026-12-09-partner-key-authorizer-denials.md`.

| Product | Hook |
| --- | --- |
| findingalpha | `backend/lambda/engine/public_api.py` `handle`, after the outcome |
| evolvesprouts | `lambda_handler` in `backend/src/app/api/admin.py`, after the response |
| siutindei | `handle_partner_routes` in `backend/src/app/api/partner_routes.py`, after the response |

## Files

- `backend/lambda/admin/board_public_api.py`
- `backend/lambda/admin/test_board_public_api.py`
- `backend/lambda/partner_key_notify/handler.py`
- `backend/infrastructure/lib/partner-key-notify.ts`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- A partner request still succeeds when mail is off or `digestTo` is empty.
- Denied known keys still reach the same function.
- The authorizer cache, the write checks, and the stored digest are unchanged.
- The plaintext key is not stored or mailed.

## Done when

`python3 -m unittest test_board_public_api.py -v` in `backend/lambda/admin` passes, and `python3 -m unittest test_handler.py -v` in `backend/lambda/partner_key_notify` passes. The mail tests show one message for two reads of one key, a second message for a write or a denial of that key, and a new claim 10 minutes later. `npm test` in `backend/infrastructure` shows the fixed function name and the invoke policy, and no SSM parameter for this function.

## Rollback

Revert the commit. Old claim rows expire by the one-day TTL. New rows are unused after the revert.

## Open questions

Product authorizers still drop revoked, expired, and CIDR denials before the handler. That follow-up is `docs/plans/2026-12-09-partner-key-authorizer-denials.md`. The shared-account assumption is the deployment layout, not a check against live account ids.
