# Plan: Visibility board links and newsletter neighbourhood

**Status**: Draft
**Zone**: yellow

## Goal

Let a content card link to pages the site always publishes (`/areas`, `/guides`, `/guides/{slug}`, `/organisers`, and `/bot`). Store optional neighbourhood slugs on a newsletter subscription, including when the address is already confirmed, and let the board read the counts.

## Non-goals

- No change to `contracts/**` or the newsletter list names.
- No public endpoint that returns email addresses.
- No change to the saved outreach sequence.
- No Search Console tool. That needs a Google credential the founder creates.
- No new catalogue focus areas, and discovery stays off.

## Files

- `backend/lambda/admin/board_content_brief.py` — allowed site paths.
- `backend/lambda/admin/test_board_content_brief.py` — the new paths pass, unknown paths still fail.
- `backend/lambda/admin/board_newsletter.py` — remember a slug on a new or existing row.
- `backend/lambda/admin/board_newsletter_area.py` — slug list, confirmed counts, no addresses.
- `backend/lambda/admin/board_tools_newsletter.py` — `newsletter_area_counts` read.
- `backend/lambda/admin/test_board_newsletter.py` — store, ignore a bad slug, add a slug to an existing row, count confirmed only.
- `docs/api/public.yaml` — note the optional field on subscribe.

## Invariants this change preserves

A subscribe request still returns the same generic 200 for an unknown address. A neighbourhood that is not `^[a-z0-9-]{1,80}$` is dropped and the subscription still proceeds. An address that is already confirmed, or waiting for confirmation, keeps that state and gains the new slug without another email. Counts include a row only when it is confirmed and not unsubscribed, and the read returns no email address. `/en/bot`, `/areas/{id}`, and `/collections/{slug}` are not accepted as card links.

## Done when

`python3 -m unittest test_board_content_brief.py test_board_newsletter.py` from `backend/lambda/admin` passes.

## Rollback

Revert the commit. Stored neighbourhood fields are unused by the sender and can stay.

## Open questions

None.
