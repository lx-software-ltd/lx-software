# Plan: Founder's calendar review fixes

**Status**: Implemented
**Zone**: yellow

## Goal

Close the calendar review findings. A monthly series keeps its day when a note or other field is saved. The tick button undoes a finished series and does nothing on a dismissed row. Keyboard users can tick a row and open its menu. Board notes sit beside the founder's note. Only the persona who added a row can change it, and no persona can reopen a row the founder ticked. Year ranges are not treated as phone numbers. A dirty new activity asks before it is discarded, clearing minutes saves as zero, a save carries the due date it loaded, an unknown activity id leaves the URL, and a tick lands in the right group immediately.

## Non-goals

No change to seed contents, route list, or partner key scope. No new board tool.

## Files

- `backend/lambda/admin/board_calendar.py`, `board_calendar_rules.py`, `board_tools_calendar.py`
- `apps/admin_web/src/components/board/BoardCalendarSection.tsx`, `src/hooks/useBoardCalendar.ts`, `src/lib/board/calendar.ts`, and the mock calendar route
- Tests next to those modules
- `docs/architecture/executive-board.md` and `apps/admin_web/docs/UI_COMPONENTS.md`

## Invariants this change preserves

A read never writes. The founder still ticks a row done. Personas still cannot delete. Rows still reject an email address or a real phone number. The 500-item cap and the file-length ceilings stay.

## Done when

`python3 -m unittest test_board_calendar.py test_board_tools_calendar.py` passes in `backend/lambda/admin`. `npm run test:unit`, `npm run lint`, and a mock-console pass of tick, save, and the discard prompt pass in `apps/admin_web`.

## Rollback

Revert the change. Stored rows keep `repeatDay` and gain `boardNotes` only after a persona writes one. Old rows still read.

## Open questions

None.
