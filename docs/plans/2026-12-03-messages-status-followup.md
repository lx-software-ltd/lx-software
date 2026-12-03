# Plan: Instagram received time, subscribed Page, WhatsApp error

**Status**: Implemented
**Zone**: yellow

## Goal

On the Siu Tin Dei Messages tab:

- "Last message received" for Instagram uses the threads the status read already
  loaded for the unread count. A thread saved before the received-time note
  existed still counts when its last message was inbound, including one whose
  preview text is empty. An outbound reply does not count and is not written
  into the stored received-time note.
- Subscribe Page stays enabled. The status read asks Meta whether this app is
  subscribed to the current Page with messages, message echoes, postbacks,
  reactions and feed. The answer, including a Meta error, is kept in this
  process and is keyed by the Page id. A stored row does not override Meta.
- A failed WhatsApp history import still returns its saved reason, next to
  Retry, so the owner can see why it failed.

## Non-goals

- No change to how a message is stored.
- No extra thread listing on the status read.
- The status read does not delete the disconnect row and does not write the
  Page subscription.

## Files

- `backend/lambda/admin/board_meta.py`
- `backend/lambda/admin/board_meta_inbox.py`
- `backend/lambda/admin/board_meta_store.py`
- `backend/lambda/admin/board_routes_messages.py`
- `backend/lambda/admin/test_board_meta_last_inbound.py`
- `apps/admin_web/src/components/board/BoardMessagesConnections.tsx`
- `apps/admin_web/src/components/board/BoardMessagesView.test.tsx`
- `apps/admin_web/src/hooks/useBoardMessages.ts`
- `apps/admin_web/src/lib/mock/routes/messages.ts`
- `docs/plans/2026-12-03-messages-status-followup.md`
- `docs/plans/README.md`

## Invariants this change preserves

- A status read still lists threads once, for the unread count, and does not
  list them again for the received time.
- A status read does not delete the WhatsApp disconnect row.
- History import still runs once. Retry stays when a step failed. A finished
  import stays finished.
- Staff and keys still see aliases.

## Done when

- `python3 -m unittest test_board_meta_last_inbound.py test_board_meta_inbox_fixes.py` in `backend/lambda/admin`
- `npx vitest run src/components/board/BoardMessagesView.test.tsx` in `apps/admin_web`
- `python3 -m ruff check` on the edited Python files
- eslint on the edited admin files
- Browser: Instagram shows a received time, WhatsApp starts disconnected with Connect visible, Subscribe Page stays enabled, and a saved import failure shows its reason

## Rollback

Revert the commit. No data migration. A leftover `meta:page-subscribed` row is ignored. A leftover `meta:last-inbound` time is only moved forward by a later inbound message.
