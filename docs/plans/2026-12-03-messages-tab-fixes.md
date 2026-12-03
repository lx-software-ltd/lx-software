# Plan: Messages tab boxes, WhatsApp errors, Instagram last received

**Status**: Implemented
**Zone**: yellow

## Goal

On the Siu Tin Dei board Messages tab:

- The connection panel and the thread pane use the same white card as Mail,
  Receivables, and the other board sections. Message rows use that surface
  instead of the gray page background.
- A WhatsApp connect error, a closed Meta window, and a failed history-import
  attempt leave the screen on their own. A "phone disconnected" line leaves
  once the number is connected again or a later WhatsApp message arrives.
- "Last message received" for Instagram follows the stored inbound message
  when the webhook note is missing. Catch-up stores those messages without
  writing that note, and the note expires while catch-up keeps the threads.

## Non-goals

- No change to how a message is stored, masked, or triaged.
- No change to the one-time history import itself. The retry button stays.
- No contract change. `lastDelivery` already exists; its Instagram value was null.

## Files

- `apps/admin_web/src/components/board/BoardMessagesView.tsx`
- `apps/admin_web/src/components/board/BoardMessagesConnections.tsx`
- `apps/admin_web/src/components/board/BoardMessagesView.test.tsx`
- `apps/admin_web/src/hooks/useBoardMessages.ts`
- `apps/admin_web/src/styles/board.css`
- `apps/admin_web/src/lib/mock/routes/messages.ts`
- `backend/lambda/admin/board_meta_inbox.py`
- `backend/lambda/admin/board_meta_whatsapp.py`
- `backend/lambda/admin/test_board_meta_inbox_fixes.py`
- `docs/plans/2026-12-03-messages-tab-fixes.md`
- `docs/plans/README.md`

## Invariants this change preserves

- A disconnect notice stays while the last WhatsApp message is older than the disconnect.
- History import still runs once. A failed step can be retried. A finished import stays finished.
- Staff and keys still see aliases. The owner still sees the real thread text.
- Mail message bodies keep their current background. Only the Messages tab changes.

## Done when

- `python3 -m unittest test_board_meta_inbox_fixes.py` in `backend/lambda/admin`
- `npx vitest run src/components/board/BoardMessagesView.test.tsx` in `apps/admin_web`
- `npm run lint` in `apps/admin_web`
- `python3 -m ruff check backend/lambda/admin/board_meta_inbox.py backend/lambda/admin/board_meta_whatsapp.py backend/lambda/admin/test_board_meta_inbox_fixes.py`
- Browser: Messages cards are white, Instagram shows a received time, a refused WhatsApp connect error clears

## Rollback

Revert the commit. No data migration. The next status read uses thread times again only after this code is deployed.
