# Plan: Instagram received time, subscribed Page, WhatsApp error

**Status**: Implemented
**Zone**: yellow

## Goal

On the Siu Tin Dei Messages tab:

- "Last message received" for Instagram uses the threads the status read already
  loaded for the unread count. A thread saved before the received-time note
  existed still counts, including one whose preview text is empty.
- Subscribe Page is disabled once this app is subscribed to the Page. A
  successful subscribe is remembered. An earlier subscribe is read from Meta
  and kept in memory for the life of the process, not written by the status
  read.
- A failed WhatsApp history import no longer returns its saved error text.
  Retry stays. The raw Graph error does not sit on the screen.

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
- Browser: Instagram shows a received time, Subscribe Page is disabled when the Page is subscribed, the saved WhatsApp import error is not on screen

## Rollback

Revert the commit. No data migration. A `meta:page-subscribed` row written by a successful subscribe is ignored by the previous code.
