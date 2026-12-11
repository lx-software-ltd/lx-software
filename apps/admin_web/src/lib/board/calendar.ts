/** Founder's calendar. Dates are Hong Kong calendar dates, never shifted by the browser zone. */

export type CalendarDueKind = "on" | "by";
export type CalendarRepeat = "none" | "daily" | "weekly" | "monthly";
export type CalendarStatus = "open" | "done" | "dismissed";
export type CalendarBucket = "overdue" | "today" | "underway" | "week" | "later" | "done" | "dismissed";

export type CalendarHistoryEntry = {
  readonly occurrence: string;
  readonly outcome: "done" | "skipped";
  readonly at: string;
  readonly by: string;
};

export type CalendarBoardNote = {
  readonly at: string;
  readonly by: string;
  readonly text: string;
};

export type CalendarItem = {
  itemId: string;
  title: string;
  detail: string;
  dueDate: string;
  dueTime: string;
  dueKind: CalendarDueKind;
  startDate: string;
  repeat: CalendarRepeat;
  repeatUntil: string;
  repeatDay: number;
  category: string;
  persona: string;
  minutes: number;
  source: string;
  note: string;
  status: CalendarStatus;
  addedBy: string;
  createdAt: string;
  updatedAt: string;
  updatedBy: string;
  doneAt: string;
  doneBy: string;
  history: CalendarHistoryEntry[];
  boardNotes: CalendarBoardNote[];
  bucket: CalendarBucket;
};

export type CalendarCounts = {
  open: number;
  overdue: number;
  today: number;
  underway: number;
  week: number;
  later: number;
  done: number;
  dismissed: number;
  doneThisWeek: number;
};

export type CalendarList = {
  today: string;
  items: CalendarItem[];
  counts: CalendarCounts;
  seed: { version: number; pending: number };
  weekCut?: string[];
  overdueGiveDate?: string[];
  needsEstimate?: string[];
  options: {
    categories: string[];
    repeats: CalendarRepeat[];
    dueKinds: CalendarDueKind[];
    statuses: CalendarStatus[];
    limits: {
      maxItems: number;
      maxTitle: number;
      maxDetail: number;
      maxNote: number;
      maxSource: number;
      maxMinutes: number;
    };
  };
};

export type CalendarDraft = {
  title: string;
  detail: string;
  dueDate: string;
  dueTime: string;
  dueKind: CalendarDueKind;
  startDate: string;
  repeat: CalendarRepeat;
  repeatUntil: string;
  category: string;
  minutes: string;
  note: string;
};

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] as const;

const GROUP_ORDER: readonly { bucket: CalendarBucket; label: string }[] = [
  { bucket: "overdue", label: "Overdue" },
  { bucket: "today", label: "Today" },
  { bucket: "underway", label: "Under way" },
  { bucket: "week", label: "Next 7 days" },
  { bucket: "later", label: "Later" },
  { bucket: "done", label: "Done" },
  { bucket: "dismissed", label: "Dismissed" },
];

export function todayHkt(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Hong_Kong",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

export function parseCalendarDate(iso: string): { year: number; month: number; day: number } | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const check = new Date(Date.UTC(year, month - 1, day));
  if (check.getUTCFullYear() !== year || check.getUTCMonth() !== month - 1 || check.getUTCDate() !== day) return null;
  return { year, month, day };
}

function utcDate(iso: string): Date | null {
  const parsed = parseCalendarDate(iso);
  if (!parsed) return null;
  return new Date(Date.UTC(parsed.year, parsed.month - 1, parsed.day));
}

export function addCalendarDays(iso: string, days: number): string {
  const base = utcDate(iso);
  if (!base) return iso;
  base.setUTCDate(base.getUTCDate() + days);
  return base.toISOString().slice(0, 10);
}

function monthAfter(iso: string, repeatDay: number): string {
  const parsed = parseCalendarDate(iso);
  if (!parsed) return iso;
  const monthIndex = parsed.month;
  const year = parsed.year + Math.floor(monthIndex / 12);
  const month = (monthIndex % 12) + 1;
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const day = Math.min(repeatDay || parsed.day, last);
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

export function stepCalendarDate(due: string, repeat: CalendarRepeat, repeatDay: number): string {
  if (repeat === "daily") return addCalendarDays(due, 1);
  if (repeat === "weekly") return addCalendarDays(due, 7);
  if (repeat === "monthly") return monthAfter(due, repeatDay);
  return due;
}

/** Next due date after a tick, or null when the series ends. */
export function rollCalendarForward(item: CalendarItem, today: string): string | null {
  let next = stepCalendarDate(item.dueDate, item.repeat, item.repeatDay || parseCalendarDate(item.dueDate)?.day || 1);
  if (next < today) {
    if (item.repeat === "daily") next = today;
    else if (item.repeat === "weekly") {
      const due = utcDate(item.dueDate);
      const now = utcDate(today);
      if (due && now) {
        const delta = Math.round((now.getTime() - due.getTime()) / 86_400_000);
        const steps = Math.ceil(delta / 7);
        next = addCalendarDays(item.dueDate, 7 * Math.max(steps, 1));
      }
    } else {
      let cursor = item.dueDate;
      for (let i = 0; i < 240 && next < today; i += 1) {
        cursor = next;
        next = stepCalendarDate(cursor, "monthly", item.repeatDay || parseCalendarDate(item.dueDate)?.day || 1);
      }
    }
  }
  if (item.repeatUntil && next > item.repeatUntil) return null;
  return next;
}

export function formatCalendarWhen(item: Pick<CalendarItem, "dueDate" | "startDate" | "dueKind" | "dueTime">): string {
  const due = parseCalendarDate(item.dueDate);
  if (!due) return item.dueDate;
  const start = item.startDate ? parseCalendarDate(item.startDate) : null;
  if (start && item.startDate !== item.dueDate) {
    const sameMonth = start.year === due.year && start.month === due.month;
    const span = sameMonth
      ? `${start.day} to ${due.day} ${MONTHS[due.month - 1]}`
      : `${start.day} ${MONTHS[start.month - 1]} to ${due.day} ${MONTHS[due.month - 1]}`;
    return item.dueKind === "by" ? `within ${span}` : span;
  }
  const day = `${WEEKDAYS[new Date(Date.UTC(due.year, due.month - 1, due.day)).getUTCDay()]} ${due.day} ${MONTHS[due.month - 1]}`;
  const timed = item.dueTime ? `${day} ${item.dueTime}` : day;
  return item.dueKind === "by" ? `by ${timed}` : timed;
}

export function formatAddedBy(addedBy: string): string {
  if (addedBy === "owner") return "You";
  if (addedBy === "seed") return "Plan";
  if (addedBy.startsWith("persona:")) return addedBy.slice("persona:".length).toUpperCase();
  if (addedBy.startsWith("apikey:")) return "Key";
  return addedBy || "You";
}

export function categoryLabel(category: string): string {
  if (!category) return "Other";
  return category.charAt(0).toUpperCase() + category.slice(1);
}

export function draftFromItem(item: CalendarItem | null, today: string): CalendarDraft {
  return {
    title: item?.title ?? "",
    detail: item?.detail ?? "",
    dueDate: item?.dueDate || today,
    dueTime: item?.dueTime ?? "",
    dueKind: item?.dueKind ?? "by",
    startDate: item?.startDate ?? "",
    repeat: item?.repeat ?? "none",
    repeatUntil: item?.repeatUntil ?? "",
    category: item?.category || "other",
    minutes: item && item.minutes ? String(item.minutes) : "",
    note: item?.note ?? "",
  };
}

export function draftsDiffer(left: CalendarDraft, right: CalendarDraft): boolean {
  return (Object.keys(left) as (keyof CalendarDraft)[]).some((key) => left[key] !== right[key]);
}

export type CalendarGroup = { readonly bucket: CalendarBucket; readonly label: string; readonly items: CalendarItem[] };

export function calendarBucket(
  item: Pick<CalendarItem, "status" | "dueDate" | "startDate">,
  today: string,
): CalendarBucket {
  if (item.status === "done") return "done";
  if (item.status === "dismissed") return "dismissed";
  if (item.dueDate < today) return "overdue";
  if (item.dueDate === today) return "today";
  if (item.startDate && item.startDate <= today && item.dueDate > today) return "underway";
  if (item.dueDate <= addCalendarDays(today, 7)) return "week";
  return "later";
}

export function groupCalendarItems(
  items: readonly CalendarItem[],
  show: "open" | "done" | "all",
): CalendarGroup[] {
  const visible = items.filter((item) => {
    if (show === "open") return item.status === "open";
    if (show === "done") return item.status === "done";
    return true;
  });
  return GROUP_ORDER.map((group) => ({
    ...group,
    items: visible.filter((item) => item.bucket === group.bucket),
  })).filter((group) => group.items.length > 0);
}

function placed(item: CalendarItem, today: string): CalendarItem {
  return { ...item, bucket: calendarBucket(item, today) };
}

/** Optimistic tick. The server response replaces it. */
export function applyCalendarOccurrence(item: CalendarItem, occurrence: "done" | "skip" | "undo", today: string): CalendarItem {
  if (item.status === "dismissed" && occurrence !== "undo") return item;
  if (item.status === "done" && occurrence === "done") return applyCalendarOccurrence(item, "undo", today);
  if (item.repeat === "none") {
    if (occurrence === "undo") return placed({ ...item, status: "open", doneAt: "", doneBy: "" }, today);
    if (occurrence === "done") return placed({ ...item, status: "done" }, today);
    return item;
  }
  if (occurrence === "undo") {
    const last = item.history[item.history.length - 1];
    return placed(
      {
        ...item,
        status: "open",
        dueDate: last?.occurrence || item.dueDate,
        history: item.history.slice(0, -1),
        doneAt: "",
        doneBy: "",
      },
      today,
    );
  }
  const next = rollCalendarForward(item, today);
  const history = [
    ...item.history,
    { occurrence: item.dueDate, outcome: occurrence === "done" ? "done" as const : "skipped" as const, at: "", by: "" },
  ].slice(-20);
  if (!next) return { ...item, status: "done", bucket: "done", history };
  return placed({ ...item, dueDate: next, status: "open", history, doneAt: "", doneBy: "" }, today);
}
