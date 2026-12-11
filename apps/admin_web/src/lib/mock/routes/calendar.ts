import {
  applyCalendarOccurrence,
  calendarBucket,
  todayHkt,
  type CalendarItem,
  type CalendarList,
} from "../../board/calendar";
import { json, parseBody, state } from "./context";
import type { MockCtx } from "./types";

const CATEGORIES = ["decide", "approve", "visit", "pitch", "community", "publish", "setup", "event", "review", "other"];

function listPayload(): CalendarList {
  const today = todayHkt();
  const items = state.calendar.map((item) => ({ ...item, bucket: calendarBucket(item, today) }));
  const counts = {
    open: 0, overdue: 0, today: 0, underway: 0, week: 0, later: 0, done: 0, dismissed: 0, doneThisWeek: 0,
  };
  for (const item of items) {
    if (item.status === "open") counts.open += 1;
    counts[item.bucket] += 1;
    if (item.status === "done") counts.doneThisWeek += 1;
  }
  const open = items.filter((item) => item.status === "open");
  const overdueGiveDate = open.filter((item) => daysBefore(item.dueDate, today) > 7).map((item) => item.title);
  const needsEstimate = open.filter((item) => !item.minutes).map((item) => item.title);
  return {
    today,
    items,
    counts,
    overdueGiveDate,
    needsEstimate,
    seed: { version: 1, pending: state.calendarSeedPending },
    options: {
      categories: CATEGORIES,
      repeats: ["none", "daily", "weekly", "monthly"],
      dueKinds: ["on", "by"],
      statuses: ["open", "done", "dismissed"],
      limits: { maxItems: 500, maxTitle: 140, maxDetail: 2000, maxNote: 2000, maxSource: 200, maxMinutes: 600 },
    },
  };
}

function daysBefore(due: string, today: string): number {
  const start = Date.parse(`${due}T00:00:00Z`);
  const end = Date.parse(`${today}T00:00:00Z`);
  if (Number.isNaN(start) || Number.isNaN(end)) return 0;
  return Math.round((end - start) / 86_400_000);
}

function itemIdFrom(path: string): string {
  return decodeURIComponent(path.split("/").pop() ?? "");
}

export function handleCalendarList(ctx: MockCtx): Response | null {
  if (ctx.method !== "GET" || ctx.path !== "/v1/admin/siutindei/board/calendar") return null;
  return json(listPayload());
}

export function handleCalendarCreate(ctx: MockCtx): Response | null {
  if (ctx.method !== "POST" || ctx.path !== "/v1/admin/siutindei/board/calendar") return null;
  const body = parseBody(ctx.init);
  if (!Number(body.minutes)) return json({ message: "minutes is required on a new activity" }, 400);
  const today = todayHkt();
  const item: CalendarItem = {
    itemId: `cal-${state.calendar.length + 1}`,
    title: String(body.title ?? ""),
    detail: String(body.detail ?? ""),
    dueDate: String(body.dueDate ?? today),
    dueTime: String(body.dueTime ?? ""),
    dueKind: body.dueKind === "on" ? "on" : "by",
    startDate: String(body.startDate ?? ""),
    repeat: body.repeat === "daily" || body.repeat === "weekly" || body.repeat === "monthly" ? body.repeat : "none",
    repeatUntil: String(body.repeatUntil ?? ""),
    repeatDay: 0,
    category: String(body.category ?? "other"),
    persona: "",
    minutes: Number(body.minutes ?? 0) || 0,
    source: "",
    note: String(body.note ?? ""),
    boardNotes: [],
    status: "open",
    addedBy: "owner",
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    updatedBy: "owner",
    doneAt: "",
    doneBy: "",
    history: [],
    bucket: "later",
  };
  item.bucket = calendarBucket(item, today);
  state.calendar = [item, ...state.calendar];
  return json({ item }, 201);
}

export function handleCalendarSeed(ctx: MockCtx): Response | null {
  if (ctx.method !== "POST" || ctx.path !== "/v1/admin/siutindei/board/calendar/seed") return null;
  const added = state.calendarSeedPending;
  state.calendarSeedPending = 0;
  return json({ added, skipped: 0, version: 1 });
}

export function handleCalendarItem(ctx: MockCtx): Response | null {
  const match = /^\/v1\/admin\/siutindei\/board\/calendar\/([^/]+)$/.exec(ctx.path);
  if (!match) return null;
  const itemId = decodeURIComponent(match[1] ?? "");
  const index = state.calendar.findIndex((item) => item.itemId === itemId);
  if (index < 0) return json({ message: "Activity not found" }, 404);
  if (ctx.method === "DELETE") {
    state.calendar = state.calendar.filter((item) => item.itemId !== itemId);
    return json({ deleted: true });
  }
  if (ctx.method !== "PUT") return null;
  const body = parseBody(ctx.init);
  const current = state.calendar[index];
  if (!current) return json({ message: "Activity not found" }, 404);
  const today = todayHkt();
  let next = { ...current, updatedAt: new Date().toISOString(), updatedBy: "owner" };
  if (typeof body.expectedDueDate === "string" && body.expectedDueDate && body.expectedDueDate !== current.dueDate) {
    return json({ message: "This activity moved. Refresh and try again." }, 409);
  }
  if (body.occurrence === "done" || body.occurrence === "skip" || body.occurrence === "undo") {
    next = applyCalendarOccurrence(next, body.occurrence, today);
  } else {
    next = {
      ...next,
      title: typeof body.title === "string" ? body.title : next.title,
      detail: typeof body.detail === "string" ? body.detail : next.detail,
      dueDate: typeof body.dueDate === "string" ? body.dueDate : next.dueDate,
      dueTime: typeof body.dueTime === "string" ? body.dueTime : next.dueTime,
      dueKind: body.dueKind === "on" || body.dueKind === "by" ? body.dueKind : next.dueKind,
      note: typeof body.note === "string" ? body.note : next.note,
      category: typeof body.category === "string" ? body.category : next.category,
      minutes: "minutes" in body ? Number(body.minutes) || 0 : next.minutes,
      status: body.status === "done" || body.status === "open" || body.status === "dismissed" ? body.status : next.status,
    };
  }
  next.bucket = calendarBucket(next, today);
  state.calendar[index] = next;
  return json({ item: next });
}

export function handleCalendarGet(ctx: MockCtx): Response | null {
  if (ctx.method !== "GET") return null;
  if (!/^\/v1\/admin\/siutindei\/board\/calendar\/[^/]+$/.test(ctx.path)) return null;
  const item = state.calendar.find((row) => row.itemId === itemIdFrom(ctx.path));
  return item ? json({ item }) : json({ message: "Activity not found" }, 404);
}
