# Plan: Partner key use mail

**Status**: Sender landed in this change. The other products wait on a red-zone approval.
**Zone**: yellow here. Wiring `findingalpha`, `evolvesprouts`, and `siutindei` is red.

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
- The claim row is keyed only by key id. Path class and source IP stay on the row as attributes of the use that sent.
- The quiet window is 600 seconds. A use 10 minutes after the sent mail may send again. A use one second earlier does not.
- Writes use the same window. They no longer mail on every request.
- The plaintext key is not a field. The mail names `keyId`.
- Mail still fails open. An empty `digestTo`, or sending switched off, leaves the request successful.
- The authorizer is unchanged. Denied known keys (revoked, expired, CIDR) already enqueue `public_api_key_notify`, and that path uses this function.

The hook for a successful use stays in the request handler. The authorizer result is cached, so a cache hit would hide later uses.

## Other products

Each product calls this function after a partner request is accepted. The call is an async invoke of `AdminApiFn`. Granting that invoke is `backend/infrastructure` here and in the caller. That zone is red. `siutindei` also marks `backend/src/app/auth/**` red, so its hook stays in the request handler, outside `auth`.

| Product | Yellow hook | Blocked by |
| --- | --- | --- |
| findingalpha | `backend/lambda/engine/public_api.py` `handle` | invoke permission |
| evolvesprouts | the partner handler outside `backend/lambda/auth` | invoke permission |
| siutindei | the partner handler outside `backend/src/app/auth` | invoke permission |

No write in those repositories until that permission is approved.

## Files

- `backend/lambda/admin/board_public_api.py`
- `backend/lambda/admin/test_board_public_api.py`
- `docs/deployment/admin-website.md`

## Invariants this change preserves

- A partner request still succeeds when mail is off or `digestTo` is empty.
- Denied known keys still reach the same function.
- The authorizer cache, the write checks, and the stored digest are unchanged.
- The plaintext key is not stored or mailed.

## Done when

`python3 -m unittest test_board_public_api.py -v` in `backend/lambda/admin` passes. The mail tests show one message for two uses of one key, a second message for a different key, and a new claim 10 minutes later.

## Rollback

Revert the commit. Old claim rows expire by the one-day TTL. New rows are unused after the revert.

## Open questions

The cross-account invoke is waiting for approval. Until then, only partner keys presented to this API send the mail.
