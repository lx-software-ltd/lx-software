import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { adminFetchJson } from "../../lib/apiAdminClient";
import type { CalendarItem, CalendarList } from "../../lib/boardModel";
import { BoardCalendarSection } from "./BoardCalendarSection";

vi.mock("../../lib/apiAdminClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/apiAdminClient")>();
  return { ...actual, adminFetchJson: vi.fn() };
});

function row(partial: Partial<CalendarItem> & Pick<CalendarItem, "itemId" | "title" | "dueDate">): CalendarItem {
  return {
    detail: "",
    dueTime: "",
    dueKind: "by",
    startDate: "",
    repeat: "none",
    repeatUntil: "",
    repeatDay: 0,
    category: "publish",
    persona: "",
    minutes: 20,
    source: "plan",
    note: "",
    status: "open",
    addedBy: "seed",
    createdAt: "",
    updatedAt: "t0",
    updatedBy: "seed",
    doneAt: "",
    doneBy: "",
    history: [],
    bucket: "later",
    ...partial,
  };
}

const items: CalendarItem[] = [
  row({ itemId: "old", title: "Delete the 41 old posts", dueDate: "2026-12-04", bucket: "overdue" }),
  row({ itemId: "week", title: "Approve the week's posts", dueDate: "2026-12-05", dueKind: "on", category: "approve", repeat: "weekly", bucket: "today" }),
  row({ itemId: "done", title: "Book the Saturday table", dueDate: "2026-12-02", status: "done", bucket: "done", category: "event" }),
];

const list: CalendarList = {
  today: "2026-12-05",
  items,
  counts: { open: 2, overdue: 1, today: 1, underway: 0, week: 0, later: 0, done: 1, dismissed: 0, doneThisWeek: 1 },
  seed: { version: 1, pending: 3 },
  options: {
    categories: ["approve", "publish", "event"],
    repeats: ["none", "weekly"],
    dueKinds: ["on", "by"],
    statuses: ["open", "done", "dismissed"],
    limits: { maxItems: 500, maxTitle: 140, maxDetail: 2000, maxNote: 2000, maxSource: 200, maxMinutes: 600 },
  },
};

function renderSection() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <BoardCalendarSection />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("BoardCalendarSection", () => {
  beforeEach(() => {
    vi.mocked(adminFetchJson).mockReset();
    vi.mocked(adminFetchJson).mockImplementation(async (_path, init) => {
      const method = init?.method ?? "GET";
      if (method === "PUT") return { item: { ...items[0], title: "Delete the old posts" } };
      if (method === "POST") return { added: 3, skipped: 0, version: 1 };
      return list;
    });
  });

  it("shows the seed banner, ticks, filters done, and saves an edit", async () => {
    renderSection();
    expect(await screen.findByText("3 planned activities not yet added")).toBeTruthy();
    expect(screen.getByText("Approve the week's posts")).toBeTruthy();
    fireEvent.click(screen.getByText("Delete the 41 old posts"));
    const title = await screen.findByLabelText("Title");
    fireEvent.change(title, { target: { value: "Delete the old posts" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      const put = vi.mocked(adminFetchJson).mock.calls.find((call) => (call[1] as RequestInit | undefined)?.method === "PUT" && String(call[0]).includes("/calendar/old") && String((call[1] as RequestInit).body).includes("Delete the old posts"));
      expect(put).toBeTruthy();
    });
    fireEvent.click(screen.getByRole("button", { name: "Done: Approve the week's posts" }));
    await waitFor(() => {
      expect(vi.mocked(adminFetchJson)).toHaveBeenCalledWith(
        expect.stringContaining("/calendar/week"),
        expect.objectContaining({ method: "PUT" }),
      );
    });
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "done" } });
    expect(screen.getByText("Book the Saturday table")).toBeTruthy();
    expect(screen.queryByText("Delete the 41 old posts")).toBeNull();
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "all" } });
    fireEvent.click(screen.getByText("Skip this time", { selector: "button" }));
    await waitFor(() => {
      const skip = vi.mocked(adminFetchJson).mock.calls.find((call) => String((call[1] as RequestInit | undefined)?.body).includes("\"skip\""));
      expect(skip).toBeTruthy();
    });
  });
});
