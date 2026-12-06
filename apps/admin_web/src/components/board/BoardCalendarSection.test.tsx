import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, useSearchParams } from "react-router-dom";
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
    boardNotes: [],
    bucket: "later",
    ...partial,
  };
}

const items: CalendarItem[] = [
  row({
    itemId: "old",
    title: "Delete the 41 old posts",
    dueDate: "2026-12-04",
    bucket: "overdue",
    boardNotes: [{ at: "2026-12-05T01:00:00Z", by: "persona:cmo", text: "The draft is ready." }],
  }),
  row({ itemId: "week", title: "Approve the week's posts", dueDate: "2026-12-05", dueKind: "on", category: "approve", repeat: "weekly", bucket: "today" }),
  row({ itemId: "done", title: "Book the Saturday table", dueDate: "2026-12-02", status: "done", bucket: "done", category: "event" }),
  row({
    itemId: "series",
    title: "Ended partner meeting",
    dueDate: "2026-12-01",
    status: "done",
    repeat: "monthly",
    repeatDay: 31,
    bucket: "done",
    history: [{ occurrence: "2026-12-01", outcome: "done", at: "t", by: "owner" }],
  }),
  row({ itemId: "gone", title: "Dropped visit", dueDate: "2026-12-03", status: "dismissed", bucket: "dismissed" }),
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

function ActivityProbe() {
  const [params] = useSearchParams();
  return <div data-testid="activity">{params.get("activity") ?? ""}</div>;
}

function renderSection(path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <BoardCalendarSection />
        <ActivityProbe />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function putBodies(): Record<string, unknown>[] {
  return vi.mocked(adminFetchJson).mock.calls
    .filter((call) => (call[1] as RequestInit | undefined)?.method === "PUT")
    .map((call) => JSON.parse(String((call[1] as RequestInit).body)) as Record<string, unknown>);
}

describe("BoardCalendarSection", () => {
  beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
      this.open = false;
    };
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
    expect(screen.getByText(/by Fri 4 Dec · Publish · Plan/)).toBeTruthy();
    expect(document.querySelector("table.admin-data-table")?.className).not.toContain(
      "admin-table-keep-cols",
    );
    expect(screen.getByRole("columnheader", { name: "When" }).className).toContain(
      "admin-col-secondary",
    );
    expect(screen.getByRole("columnheader", { name: "Done" }).className).toContain(
      "admin-col-control",
    );
    fireEvent.click(screen.getByText("Delete the 41 old posts"));
    expect(await screen.findByText("CMO: The draft is ready.")).toBeTruthy();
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

  it("leaves the row closed when Enter is pressed on the tick button", async () => {
    renderSection();
    const tick = await screen.findByRole("button", { name: "Done: Approve the week's posts" });
    fireEvent.keyDown(tick, { key: "Enter" });
    expect(screen.queryByLabelText("Title")).toBeNull();
    const summary = screen.getByText("Delete the 41 old posts").closest("tr");
    fireEvent.keyDown(summary!, { key: "Enter" });
    expect(await screen.findByLabelText("Title")).toBeTruthy();
  });

  it("saves a cleared minute count with the due date the row was opened on", async () => {
    renderSection();
    fireEvent.click(await screen.findByText("Delete the 41 old posts"));
    fireEvent.change(await screen.findByLabelText("Minutes"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      const body = putBodies().at(-1);
      expect(body?.minutes).toBe(0);
      expect(body?.expectedDueDate).toBe("2026-12-04");
    });
  });

  it("asks before discarding a new activity", async () => {
    renderSection();
    fireEvent.click(await screen.findByRole("button", { name: "New activity" }));
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Call the printer" } });
    fireEvent.click(screen.getByText("Delete the 41 old posts"));
    const dialog = screen.getByRole("heading", { name: "Discard unsaved changes?" }).closest("dialog");
    expect(dialog).toHaveProperty("open", true);
  });

  it("drops an unknown activity id and keeps a known one", async () => {
    const missing = renderSection("/?activity=missing");
    await screen.findByText("Approve the week's posts");
    await waitFor(() => expect(screen.getByTestId("activity").textContent).toBe(""));
    missing.unmount();
    renderSection("/?activity=old");
    await screen.findByText("CMO: The draft is ready.");
    expect(screen.getByTestId("activity").textContent).toBe("old");
  });

  it("undoes a finished series and leaves a dismissed row unticked", async () => {
    renderSection();
    await screen.findByText("Approve the week's posts");
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "all" } });
    const dropped = screen.getByRole("button", { name: "Done: Dropped visit" });
    expect((dropped as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Done: Ended partner meeting" }));
    await waitFor(() => expect(putBodies().some((body) => body.occurrence === "undo")).toBe(true));
    fireEvent.click(screen.getAllByText("Dismiss", { selector: "button" })[0]!);
    await waitFor(() => expect(putBodies().some((body) => body.status === "dismissed")).toBe(true));
  });
});
