# Plan: Calendar mobile layout

**Status**: Implemented
**Zone**: yellow

## Goal

Make the Executive Board Calendar section readable on phones. Today `admin-table-keep-cols` keeps When and Activity side by side, so both columns squeeze and wrap letter-by-letter.

## Non-goals

No calendar behaviour change (tick, filters, editor, seed). No LinkedIn calendar. No redesign of the desktop table.

## Files

- `apps/admin_web/src/lib/adminTablePriority.ts` — map `tick` to a control column class
- `apps/admin_web/src/styles/tables.css` — keep the tick on phones; hide later primaries as usual
- `apps/admin_web/src/components/board/BoardCalendarSection.tsx` — When secondary; date in activity meta; drop keep-cols
- `apps/admin_web/src/lib/adminTablePriority.test.ts`, `AdminDataTable.test.tsx`, `BoardCalendarSection.test.tsx`
- `apps/admin_web/docs/UI_COMPONENTS.md` — document the tick/control column

## Invariants this change preserves

Phone tables still show one identifying column plus the kebab. Secondary values stay reachable via `AdminDataTableCellMeta`. The tick button stays usable without a horizontal scroll.

## Done when

- Unit tests for the tick column class and the calendar meta line pass
- `npm run lint`, `npm run test:unit`, and `npm run build` in `apps/admin_web` pass
- Mobile screenshot of the Calendar tab under `dev:mock` shows a readable Activity column with When in the meta line

## Rollback

Revert the change.

## Open questions

None.
