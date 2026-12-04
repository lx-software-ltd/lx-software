# Plan: Visibility board links and newsletter neighbourhood

**Status**: Draft
**Zone**: yellow

## Goal

Let a content card link to the new public pages (areas, guides, organisers, collections, and `/bot`). Store an optional neighbourhood slug on a newsletter subscription and count confirmed subscribers by that slug.

## Non-goals

- No change to `contracts/**` or the newsletter list names.
- No public endpoint that returns email addresses.
- No change to the saved outreach sequence.
- No Search Console tool. That needs a Google credential the founder creates.
- No new catalogue focus areas, and discovery stays off.

## Files

- `backend/lambda/admin/board_content_brief.py` — allowed site paths.
- `backend/lambda/admin/test_board_content_brief.py` — the new paths pass, unknown paths still fail.
- `backend/lambda/admin/board_newsletter.py` — optional neighbourhood, confirmed counts.
- `backend/lambda/admin/test_board_newsletter.py` — store, ignore a bad slug, count confirmed only.
- `docs/api/public.yaml` — note the optional field on subscribe.

## Invariants this change preserves

A subscribe request still returns the same generic 200 for an unknown address. A neighbourhood that is not `^[a-z0-9-]{1,80}$` is dropped and the subscription still proceeds. Counts include a row only when it is confirmed and not unsubscribed.

## Done when

`python3 -m unittest test_board_content_brief.py test_board_newsletter.py` from `backend/lambda/admin` passes.

## Rollback

Revert the commit. Stored neighbourhood fields are unused by the sender and can stay.

## Open questions

None.
