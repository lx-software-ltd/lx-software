# Plan: WhatsApp history import error, subscribed Page, message filters

**Status**: Implemented
**Zone**: yellow

## Goal

On the Siu Tin Dei Messages tab:

- A history import Meta refuses with Graph code 131000 and subcode 10
  ("only available to WhatsApp Business App phone numbers onboarded on to
  WhatsApp Business Platform") is stored as the recovery steps, not the raw
  JSON. The console does not show that error. A number already recorded as
  not on the WhatsApp Business app is refused before `smb_app_data` is
  called. Any other Meta error stays as it is on the stored step.
- When the Page is subscribed, only the words "This Page is subscribed" are bold.
- The All / WhatsApp / Facebook / Instagram filters use the same small
  outline chips as Mail. Each channel name, on a chip and on a thread,
  has its Bootstrap icon on the left.

## Non-goals

- No change to the Embedded Signup launch, the Graph version, or the
  `smb_app_data` request body. Meta still decides whether the number was
  onboarded. Retrying the same connection does not make this error succeed.
- No second history import after one Meta accepted.
- No contract change.

## Files

- `docs/plans/2026-12-08-messages-history-and-filters.md`
- `docs/plans/README.md`
- `docs/architecture/executive-board.md`
- `docs/deployment/admin-website.md`
- `backend/lambda/admin/board_meta_whatsapp.py`
- `backend/lambda/admin/test_board_meta_whatsapp_history.py`
- `apps/admin_web/src/components/board/BoardMessagesConnections.tsx`
- `apps/admin_web/src/components/board/BoardMessagesView.tsx`
- `apps/admin_web/src/components/board/BoardMessagesView.test.tsx`
- `apps/admin_web/src/lib/mock/routes/messages.ts`

## Invariants this change preserves

- A step Meta accepted is never sent again. A finished import stays finished.
- Two clicks cannot run the import twice.
- A different Meta failure is still stored on the step. The console does not show it.
- Subscribe Page stays enabled when the Page is already subscribed.
- Staff and keys still see aliases.

## Done when

- `python3 -m unittest test_board_meta_whatsapp_history.py test_board_meta_inbox_fixes.py` in `backend/lambda/admin`
- `npx vitest run src/components/board/BoardMessagesView.test.tsx` in `apps/admin_web`
- `npm run lint` in `apps/admin_web`
- `python3 -m ruff check` on the edited Python files
- Browser on `npm run dev:mock`: chips match Mail, each channel name has its icon, only "This Page is subscribed" is bold, and a saved history error is not on the page

## Rollback

Revert the commit. A sync row already rewritten to the plain sentence stays that way. The next import of a different failure overwrites it.

## Open questions

None. Meta's coexistence document still requires offboarding and a new Embedded Signup before history can be requested again.
