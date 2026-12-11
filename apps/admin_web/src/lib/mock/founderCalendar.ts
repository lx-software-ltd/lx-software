import {
  addCalendarDays,
  calendarBucket,
  todayHkt,
  type CalendarHistoryEntry,
  type CalendarItem,
} from "../board/calendar";

function row(partial: Partial<CalendarItem> & Pick<CalendarItem, "itemId" | "title" | "dueDate">, today: string): CalendarItem {
  const item: CalendarItem = {
    detail: "",
    dueTime: "",
    dueKind: "by",
    startDate: "",
    repeat: "none",
    repeatUntil: "",
    repeatDay: 0,
    category: "other",
    persona: "",
    minutes: 0,
    source: "plan",
    note: "",
    boardNotes: [],
    status: "open",
    addedBy: "seed",
    createdAt: "2026-12-05T00:00:00+08:00",
    updatedAt: "2026-12-05T00:00:00+08:00",
    updatedBy: "seed",
    doneAt: "",
    doneBy: "",
    history: [] as CalendarHistoryEntry[],
    bucket: "later",
    ...partial,
  };
  item.bucket = calendarBucket(item, today);
  return item;
}

export function founderCalendarFixture(now: Date = new Date()): CalendarItem[] {
  const today = todayHkt(now);
  return [
    row({ itemId: "vis-old-posts", title: "Delete the 41 old posts", dueDate: addCalendarDays(today, -1), category: "publish", minutes: 20 }, today),
    row({ itemId: "gate-overdue", title: "Give a date for the old visit", dueDate: addCalendarDays(today, -10), category: "visit", minutes: 30 }, today),
    row({ itemId: "gate-estimate", title: "Estimate the hall visit", dueDate: today, category: "visit" }, today),
    row({ itemId: "rt-week-posts", title: "Approve the week's posts", dueDate: today, dueKind: "on", category: "approve", minutes: 20, repeat: "weekly", repeatUntil: "2027-09-30" }, today),
    row({
      itemId: "vis-camp-guide",
      title: "Read the Summer Camp Guide",
      dueDate: addCalendarDays(today, 40),
      category: "review",
      minutes: 30,
      boardNotes: [{ at: "2026-12-05T01:00:00Z", by: "persona:cmo", text: "The draft is ready." }],
    }, today),
    row({
      itemId: "stl-done-sample",
      title: "Book the Saturday table",
      dueDate: addCalendarDays(today, -3),
      category: "event",
      status: "done",
      doneAt: `${addCalendarDays(today, -3)}T02:00:00Z`,
      doneBy: "owner",
    }, today),
  ];
}

export const FOUNDER_CALENDAR_SEED_PENDING = 3;
