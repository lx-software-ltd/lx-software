import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { adminFetchJson } from "../lib/apiAdminClient";
import {
  applyCalendarOccurrence,
  boardCalendarItemPath,
  boardCalendarPath,
  boardCalendarSeedPath,
  type CalendarDraft,
  type CalendarItem,
  type CalendarList,
} from "../lib/boardModel";
import { BOARD_QUERY_KEY } from "./useBoard";

export const BOARD_CALENDAR_KEY = [...BOARD_QUERY_KEY, "calendar"] as const;

export type CalendarWriteBody = Partial<CalendarDraft> & {
  readonly occurrence?: "done" | "skip" | "undo";
  readonly expectedDueDate?: string;
  readonly status?: CalendarItem["status"];
  readonly minutes?: number | string;
};

function minutesOf(draft: { minutes?: number | string }): number | undefined {
  if (draft.minutes === undefined) return undefined;
  if (draft.minutes === "") return 0;
  const minutes = typeof draft.minutes === "number" ? draft.minutes : Number(draft.minutes);
  return Number.isFinite(minutes) ? minutes : undefined;
}

function bodyFor(draft: CalendarWriteBody): Record<string, unknown> {
  const minutes = minutesOf(draft);
  return {
    title: draft.title,
    detail: draft.detail,
    dueDate: draft.dueDate,
    dueTime: draft.dueTime,
    dueKind: draft.dueKind,
    startDate: draft.repeat && draft.repeat !== "none" ? "" : draft.startDate,
    repeat: draft.repeat,
    repeatUntil: draft.repeat === "none" ? "" : draft.repeatUntil,
    category: draft.category,
    note: draft.note,
    ...(draft.status ? { status: draft.status } : {}),
    ...(draft.expectedDueDate ? { expectedDueDate: draft.expectedDueDate } : {}),
    ...(minutes !== undefined ? { minutes } : {}),
  };
}

export function calendarCreateMutationOptions(qc: QueryClient) {
  return {
    mutationFn: async (draft: CalendarDraft) => {
      const res = await adminFetchJson<{ item: CalendarItem }>(boardCalendarPath(), {
        method: "POST",
        body: JSON.stringify(bodyFor(draft)),
      });
      return res.item;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: BOARD_CALENDAR_KEY });
    },
  };
}

export function calendarUpdateMutationOptions(qc: QueryClient) {
  return {
    mutationFn: async ({ itemId, body }: { readonly itemId: string; readonly body: CalendarWriteBody }) => {
      const payload = body.occurrence
        ? { occurrence: body.occurrence, expectedDueDate: body.expectedDueDate }
        : bodyFor(body);
      const res = await adminFetchJson<{ item: CalendarItem }>(boardCalendarItemPath(itemId), {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      return res.item;
    },
    onMutate: async (vars: { itemId: string; body: CalendarWriteBody }) => {
      await qc.cancelQueries({ queryKey: BOARD_CALENDAR_KEY });
      const previous = qc.getQueryData<CalendarList>(BOARD_CALENDAR_KEY);
      if (previous && vars.body.occurrence) {
        qc.setQueryData<CalendarList>(BOARD_CALENDAR_KEY, {
          ...previous,
          items: previous.items.map((item) =>
            item.itemId === vars.itemId
              ? applyCalendarOccurrence(item, vars.body.occurrence ?? "done", previous.today)
              : item,
          ),
        });
      }
      return { previous };
    },
    onError: (_err: unknown, _vars: { itemId: string; body: CalendarWriteBody }, context?: { previous?: CalendarList }) => {
      if (context?.previous) qc.setQueryData(BOARD_CALENDAR_KEY, context.previous);
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: BOARD_CALENDAR_KEY });
    },
  };
}

export function calendarDeleteMutationOptions(qc: QueryClient) {
  return {
    mutationFn: async (itemId: string) => {
      await adminFetchJson<{ deleted: boolean }>(boardCalendarItemPath(itemId), { method: "DELETE" });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: BOARD_CALENDAR_KEY });
    },
  };
}

export function calendarSeedMutationOptions(qc: QueryClient) {
  return {
    mutationFn: async () => adminFetchJson<{ added: number; skipped: number; version: number }>(boardCalendarSeedPath(), { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: BOARD_CALENDAR_KEY });
    },
  };
}

export function useBoardCalendar() {
  const qc = useQueryClient();
  const list = useQuery({
    queryKey: BOARD_CALENDAR_KEY,
    queryFn: () => adminFetchJson<CalendarList>(boardCalendarPath()),
  });
  const create = useMutation(calendarCreateMutationOptions(qc));
  const update = useMutation(calendarUpdateMutationOptions(qc));
  const remove = useMutation(calendarDeleteMutationOptions(qc));
  const seed = useMutation(calendarSeedMutationOptions(qc));
  return { list, create, update, remove, seed };
}
