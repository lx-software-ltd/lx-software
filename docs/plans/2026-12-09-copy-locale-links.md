# Plan: Refuse a site URL whose locale does not match the copy

**Status**: Implemented
**Zone**: yellow

## Goal

English copy may not carry a `siutindei.com` URL on `/zh-HK`. Traditional Chinese copy may not carry one on `/en`. Staging refuses the item with a reason, so a bilingual Channel post cannot paste one locale into both languages.

## Non-goals

- Changing how Facebook and Instagram attach `linkPath` (one path on the card).
- Rewriting URLs. The seat fixes the copy and stages it again.
- Scanning staff markdown that is not a content item.

## Files

- `backend/lambda/admin/board_content_brief.py`
- `backend/lambda/admin/test_board_content_brief.py`
- `docs/architecture/executive-board.md`

## Invariants this change preserves

- `siutindei.com` with no locale path still passes (Instagram captions that name the host only).
- `linkPath` is still one field; only URLs inside `copyEn` and `copyZh` are matched to language.
- Other `check_item` reasons are unchanged.

## Done when

`python3 -m unittest test_board_content_brief.py` in `backend/lambda/admin` shows:

- English copy with a `/zh-HK` site URL is refused; Chinese copy with `/en` is refused.
- Matching locales, and a host with no path, pass.
- The Channel brief tells the seat to use `/zh-HK` in `copyZh` and `/en` in `copyEn`.

## Rollback

Revert the commit. Items already staged keep the URLs they have.

## Open questions

None.
