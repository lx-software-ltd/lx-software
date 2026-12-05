# Plan: Founder's calendar

**Status**: Implemented
**Zone**: yellow, plus the approved admin route entries in `backend/infrastructure`

## Goal

A Calendar section on the Siu Tin Dei Executive Board lists the activities the founder has to do, when or by when. The founder ticks them off. Personas can see the list and add activities. A full-scope partner key can create, read, update, and delete. The planned marketing activities are added by an explicit seed, not by opening the list.

## Non-goals

No month grid. No merge with Next actions. No seat access change. No daily-digest block. No iCal feed. Derived dates stay generated and are marked in the source line.

## Files

- `backend/lambda/admin/board_calendar.py`, `board_calendar_rules.py`, `board_calendar_http.py`, `board_calendar_seed.py`, `board_tools_calendar.py`, `board_data/founder_calendar_seed.json`
- Hooks in `board_delegate.py`, `board_context.py`, `board_tools_board.py`
- Admin routes in `backend/infrastructure/lib/admin-api-routes.ts` and `docs/api/admin.yaml`
- `apps/admin_web/src/components/board/BoardCalendarSection.tsx` and the mock under `src/lib/mock/`

## Invariants this change preserves

A read never writes. Rows contain no email address or phone number. The board cannot mark a row done or delete one. Capped files do not grow. No shared contract changes. `propose` creates an Approval; `act` writes directly.

## Done when

Calendar unit tests, the admin route-stage test, OpenAPI route check, admin lint, unit tests, and build pass. The mock Calendar tab shows the seed banner and an activity.

## Rollback

Revert the change. Rows under `BOARD#siuTinDei#calendar` are inert if the routes are gone.

## Open questions

None. The defaults are the ones implemented: normal global mode, agenda list, seats unchanged, digest unchanged, derived dates kept.
