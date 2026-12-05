import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { calendarUpdateMutationOptions } from "../../hooks/useBoardCalendar";
import { BOARD_CALENDAR_KEY } from "../../hooks/useBoardCalendar";
import {
  applyCalendarOccurrence,
  calendarBucket,
  formatCalendarWhen,
  groupCalendarItems,
  rollCalendarForward,
  type CalendarItem,
  type CalendarList,
} from "./calendar";

function item(partial: Partial<CalendarItem> & Pick<CalendarItem, "itemId" | "title" | "dueDate">): CalendarItem {
  return {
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
    source: "",
    note: "",
    status: "open",
    addedBy: "owner",
    createdAt: "",
    updatedAt: "",
    updatedBy: "",
    doneAt: "",
    doneBy: "",
    history: [],
    boardNotes: [],
    bucket: "later",
    ...partial,
  };
}

describe("formatCalendarWhen", () => {
  it("uses the calendar date, not the browser zone", () => {
    expect(formatCalendarWhen(item({ itemId: "a", title: "Old posts", dueDate: "2026-12-04" }))).toBe("by Fri 4 Dec");
    expect(formatCalendarWhen(item({ itemId: "b", title: "Gate", dueDate: "2026-12-05", dueKind: "on", dueTime: "18:00" }))).toBe("Sat 5 Dec 18:00");
    expect(formatCalendarWhen(item({
      itemId: "c",
      title: "Pitches",
      dueDate: "2026-12-13",
      startDate: "2026-12-07",
    }))).toBe("within 7 to 13 Dec");
    expect(formatCalendarWhen(item({
      itemId: "d",
      title: "Homework",
      dueDate: "2026-12-20",
      dueKind: "on",
      startDate: "2026-12-05",
    }))).toBe("5 to 20 Dec");
  });
});

describe("calendar recurrence", () => {
  it("keeps the 31st across a short month", () => {
    const row = item({
      itemId: "monthly",
      title: "Partner meeting",
      dueDate: "2026-01-31",
      repeat: "monthly",
      repeatDay: 31,
      repeatUntil: "2027-09-30",
    });
    expect(rollCalendarForward({ ...row, dueDate: "2026-01-31" }, "2026-02-01")).toBe("2026-02-28");
    expect(rollCalendarForward({ ...row, dueDate: "2026-02-28", repeatDay: 31 }, "2026-03-02")).toBe("2026-03-31");
  });

  it("moves a ticked row optimistically", async () => {
    const row = item({
      itemId: "monthly",
      title: "Partner meeting",
      dueDate: "2026-01-31",
      repeat: "monthly",
      repeatDay: 31,
      bucket: "overdue",
    });
    const list: CalendarList = {
      today: "2026-03-02",
      items: [row],
      counts: { open: 1, overdue: 1, today: 0, underway: 0, week: 0, later: 0, done: 0, dismissed: 0, doneThisWeek: 0 },
      seed: { version: 1, pending: 0 },
      options: { categories: [], repeats: [], dueKinds: [], statuses: [], limits: { maxItems: 1, maxTitle: 1, maxDetail: 1, maxNote: 1, maxSource: 1, maxMinutes: 1 } },
    };
    const qc = new QueryClient();
    qc.setQueryData(BOARD_CALENDAR_KEY, list);
    const options = calendarUpdateMutationOptions(qc);
    await options.onMutate?.({ itemId: "monthly", body: { occurrence: "done", expectedDueDate: "2026-01-31" } });
    const next = qc.getQueryData<CalendarList>(BOARD_CALENDAR_KEY);
    expect(next?.items[0]?.dueDate).toBe("2026-03-31");
    expect(next?.items[0]?.status).toBe("open");
    expect(next?.items[0]?.bucket).toBe("later");
    expect(applyCalendarOccurrence(row, "done", "2026-03-02").dueDate).toBe("2026-03-31");
  });

  it("keeps a ticked row in the group its next date belongs to", () => {
    const weekly = item({
      itemId: "weekly",
      title: "Approve the week's posts",
      dueDate: "2026-12-05",
      repeat: "weekly",
      bucket: "today",
    });
    expect(applyCalendarOccurrence(weekly, "done", "2026-12-05").bucket).toBe("week");
    const done = item({
      itemId: "old",
      title: "Old posts",
      dueDate: "2026-12-01",
      status: "done",
      bucket: "done",
    });
    expect(applyCalendarOccurrence(done, "undo", "2026-12-05").bucket).toBe("overdue");
    const dismissed = item({
      itemId: "gone",
      title: "Dropped visit",
      dueDate: "2026-12-03",
      status: "dismissed",
      repeat: "weekly",
      bucket: "dismissed",
    });
    expect(applyCalendarOccurrence(dismissed, "done", "2026-12-05")).toMatchObject({ status: "dismissed", dueDate: "2026-12-03" });
  });
});

describe("groupCalendarItems", () => {
  it("hides finished rows from the open view", () => {
    const open = item({ itemId: "open", title: "Today", dueDate: "2026-12-05", bucket: calendarBucket({ status: "open", dueDate: "2026-12-05", startDate: "" }, "2026-12-05") });
    const done = item({ itemId: "done", title: "Finished", dueDate: "2026-12-01", status: "done", bucket: "done" });
    expect(groupCalendarItems([open, done], "open").map((group) => group.bucket)).toEqual(["today"]);
    expect(groupCalendarItems([open, done], "done").map((group) => group.label)).toEqual(["Done"]);
  });
});
