# Plan: WhatsApp Channel as a hand-posted content channel

**Status**: Approved in chat on 8 December 2026, then implemented
**Zone**: red (`contracts/**`), plus yellow board content

## Goal

The weekly content plan includes one WhatsApp Channel post, the Thursday List at 20:00 HKT. The founder posts it by hand. The content grid shows the channel next to the other assisted channels.

## Non-goals

No API post to a WhatsApp Channel. Meta has no Channel publish call. No change to the owner-only settings routes.

## Files

- `contracts/board-staff.json` and the generated copies
- `backend/lambda/admin/board_content.py`, `board_content_brief.py`, `board_store.py`, `board_tools_content.py`
- `apps/admin_web/src/components/board/BoardContentSection.tsx`
- `apps/admin_web/src/lib/mock/contentPlan.ts`

## Invariants this change preserves

Facebook and Instagram still wait for approval and still publish through Meta. Assisted channels stay hand-posted. `perWeek` counts do not include the Channel. A board that already saved the two older assisted channels still gets this one. Capped files do not grow.

## Done when

`python3 scripts/check-contracts.py`, the content-brief unit tests, ruff, and the admin content-plan unit test pass.

## Rollback

Revert the commit. A Channel item already staged stays a document the founder can ignore.

## Open questions

None. The channel id is `assisted_whatsapp_channel`.
