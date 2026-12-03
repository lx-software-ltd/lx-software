# Plan: Messages tab boxes, WhatsApp errors, Instagram last received

**Status**: Implemented
**Zone**: yellow

## Goal

On the Siu Tin Dei board Messages tab:

- The connection panel and the thread pane use the same white card as Mail,
  Receivables, and the other board sections. Message rows use that surface
  instead of the gray page background.
- A WhatsApp connect error, a closed Meta window, a failed history import, and
  the saved "Last attempt" reason stay on screen, in an alert, the same way a
  Subscribe Page error and a status error stay. Nothing clears them on a timer.
- "Last message received" is the inbound time recorded when the message is
  stored. The hourly catch-up also records threads it does not insert, so a
  message that arrived through catch-up is included after the webhook note
  expires. A status read only looks up that record.

## Non-goals

- No change to how a message is stored, masked, or triaged.
- No change to the one-time history import itself. The retry button stays, and
  the saved reason stays beside it.
- No contract change. `lastDelivery` already exists.
- No change to the disconnect timestamp format, or to the webhook note meaning
  the time the note was written.

## Files

- `apps/admin_web/src/components/board/BoardMessagesView.tsx`
- `apps/admin_web/src/components/board/BoardMessagesConnections.tsx`
- `apps/admin_web/src/components/board/BoardMessagesView.test.tsx`
- `apps/admin_web/src/hooks/useBoardMessages.ts`
- `apps/admin_web/src/styles/board.css`
- `apps/admin_web/src/lib/mock/routes/messages.ts`
- `backend/lambda/admin/board_meta_inbox.py`
- `backend/lambda/admin/board_meta_store.py`
- `backend/lambda/admin/board_meta_backfill.py`
- `backend/lambda/admin/board_meta_whatsapp.py`
- `backend/lambda/admin/test_board_meta_last_inbound.py`
- `docs/plans/2026-12-03-messages-tab-fixes.md`
- `docs/plans/README.md`

## Invariants this change preserves

- A status read does not write. It hides a disconnect notice when a later
  WhatsApp inbound is already recorded, and leaves the disconnect row in place.
- The disconnect row is deleted when the number is connected, or when a later
  WhatsApp inbound is stored. An older imported message leaves the row.
- History import still runs once. A failed step can be retried. A finished
  import stays finished. The saved error text stays with the Retry button.
- Staff and keys still see aliases. The owner still sees the real thread text.
- Mail message bodies keep their current background. Only the Messages tab changes.

## Done when

- `python3 -m unittest test_board_meta_inbox_fixes.py test_board_meta_last_inbound.py` in `backend/lambda/admin`
- `npx vitest run src/components/board/BoardMessagesView.test.tsx` in `apps/admin_web`
- `npm run lint` in `apps/admin_web`
- `python3 -m ruff check` on the edited Python files
- Browser: Messages cards are white, Instagram shows the received time from status, a refused WhatsApp connect error stays on screen

## Rollback

Revert the commits. No data migration. A `meta:last-inbound` row may remain; the previous status read ignores it and uses the webhook note. A disconnect row already deleted by a later WhatsApp message, or by connecting the number, stays deleted.
