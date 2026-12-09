# Plan: Partner key authorizer denials

**Status**: Draft
**Zone**: red

## Goal

A partner key that a product authorizer rejects still sends the same `Partner key used` mail. The denial kinds are revoked, expired, and outside the CIDR list. This API already mails those from its own authorizer. `findingalpha`, `evolvesprouts`, and `siutindei` do not, because the authorizer returns before the request handler that reports a use.

## Non-goals

- Changing the 10-minute window, the forwarder name, or the report payload.
- Mailing a request that has no recognizable key id.
- Reporting an allowed use from the authorizer. The handler already does that, and the authorizer cache would hide later uses.

## Files

- `findingalpha` public API key authorizer, deny path only
- `evolvesprouts` `backend/lambda/authorizers/**`, deny path only
- `siutindei` partner API key authorizer, deny path only

Each deny path calls the product's existing reporter with `kind` `denied` and a short reason (`revoked`, `expired`, or `cidr`). The handler hook stays for requests the authorizer allows. A cached deny does not call the authorizer again until the cache expires, so one mail per cache window is enough.

## Invariants this change preserves

- A rejected key still gets no access.
- The report names the key id and does not carry the bearer token.
- A missed report does not change the authorizer's deny.

## Done when

Each product has a test where a revoked or expired key is denied and the reporter is called once with `kind` `denied`. An allowed key is not reported by the authorizer. This plan is not that change. The authorizer paths are red and need approval before any edit.

## Rollback

Revert the authorizer commits. Denied keys stop mailing. Allowed uses keep mailing from the handlers.

## Open questions

None until the red-zone edit is approved.
