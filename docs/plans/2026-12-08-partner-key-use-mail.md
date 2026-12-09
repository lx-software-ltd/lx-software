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
- The claim row is keyed by product and key id. The same id in two products does not share a window. Path class and source IP stay on the row as attributes of the use that sent.
- The quiet window is 600 seconds. A use 10 minutes after the sent mail may send again. A use one second earlier does not.
- Writes use the same window. They no longer mail on every request.
- The plaintext key is not a field. The mail names `keyId`.
- Mail still fails open. An empty `digestTo`, or sending switched off, leaves the request successful.
- The authorizer is unchanged. Denied known keys (revoked, expired, CIDR) already enqueue `public_api_key_notify`, and that path uses this function.

The hook for a successful use stays in the request handler. The authorizer result is cached, so a cache hit would hide later uses.

## Other products

Each product reports a use to `PartnerKeyNotifyFn`. That function builds `public_api_key_notify` and invokes `AdminApiFn`. A product role can invoke only the forwarder, so it cannot start a board worker. The forwarder's ARN is the SSM parameter `/lxsoftware/partner-key-notify-function-arn`. Deploy this stack first. A product deploy that cannot resolve the parameter stops.

The hook stays in the request handler. The authorizer result is cached, so a cache hit would hide later uses. `siutindei` `backend/src/app/auth/**` stays untouched.

| Product | Hook |
| --- | --- |
| findingalpha | `backend/lambda/engine/public_api.py` `handle` |
| evolvesprouts | `require_api_token` in `backend/src/app/api/partner/token_auth.py` |
| siutindei | `handle_partner_routes` in `backend/src/app/api/partner_routes.py` |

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

`python3 -m unittest test_board_public_api.py -v` in `backend/lambda/admin` passes, and `python3 -m unittest test_handler.py -v` in `backend/lambda/partner_key_notify` passes. The mail tests show one message for two uses of one key, a second message for a different key or a different product, and a new claim 10 minutes later. `npm test` in `backend/infrastructure` shows the forwarder, the SSM parameter, and the invoke policy.

## Rollback

Revert the commit. Old claim rows expire by the one-day TTL. New rows are unused after the revert.

## Open questions

None. The products share this account, so the invoke is an identity policy on the caller. `AdminApiFn` does not gain a resource-based permission.
