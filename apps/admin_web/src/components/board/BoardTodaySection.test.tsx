import { fireEvent, render as rtlRender, screen, waitFor, type RenderResult } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { AdminApiError } from "../../lib/apiAdminClient";
import { boardOverviewFixture } from "../../lib/mock/fixtures";
import { BoardTodaySection } from "./BoardTodaySection";
import { BOARD_QUERY_KEY } from "../../hooks/useBoard";
import type { BoardOverview } from "../../lib/boardModel";

const fetchJson = vi.hoisted(() => vi.fn());
vi.mock("../../lib/apiAdminClient", async () => {
  const actual = await vi.importActual<typeof import("../../lib/apiAdminClient")>("../../lib/apiAdminClient");
  return {
    ...actual,
    adminFetchJson: (...args: unknown[]) => fetchJson(...args),
    getAdminApiErrorMessage: () => "Save failed.",
  };
});

const reviewState = vi.hoisted(() => ({
  review: {
    date: "2026-12-11",
    scoreboard: "Web sessions, last 7 days: 32. Target: none. Pace: no target.",
    openAsks: [{ id: "ask-1", ask: "Draft the pricing note" }],
    memo: "Pace is unread on search. Three parent threads closed. Stop carrying items with no owner.",
  },
}));

vi.mock("../../hooks/useBoardReview", () => ({
  useBoardReview: () => ({
    review: reviewState.review,
    isLoading: false,
    isError: false,
    error: null,
  }),
}));

function render(ui: React.ReactElement, overview: BoardOverview = boardOverviewFixture): { client: QueryClient } & RenderResult {
  const client = new QueryClient();
  client.setQueryData(BOARD_QUERY_KEY, overview);
  const result = rtlRender(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
  return { client, ...result };
}

describe("BoardTodaySection", () => {
  it("shows the memo, scoreboard, asks and strategy", () => {
    const onOpenReview = vi.fn();
    render(<BoardTodaySection overview={boardOverviewFixture} onOpenReview={onOpenReview} />);
    expect(screen.getByRole("region", { name: "Today" })).toHaveTextContent("Three parent threads closed");
    expect(screen.getByText("Web sessions, last 7 days: 32. Target: none. Pace: no target.")).toBeTruthy();
    expect(screen.getByText("Draft the pricing note")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Strategy" })).toHaveTextContent("Parents find a Saturday activity");
    fireEvent.click(screen.getByRole("button", { name: "Open the daily review" }));
    expect(onOpenReview).toHaveBeenCalled();
    expect(screen.getByLabelText("Thesis")).toHaveValue("Parents find a Saturday activity in one search.");
  });

  it("keeps a saved thesis on the overview", async () => {
    fetchJson.mockResolvedValueOnce({ settings: boardOverviewFixture.settings });
    const { client } = render(<BoardTodaySection overview={boardOverviewFixture} onOpenReview={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Thesis"), {
      target: { value: "Parents find a Saturday activity in one search. Directory first." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save thesis" }));
    await waitFor(() => {
      expect(client.getQueryData<BoardOverview>(BOARD_QUERY_KEY)?.strategy?.thesis).toContain("Directory first");
    });
    expect(JSON.parse(String(fetchJson.mock.calls[0][1]?.body)).strategy).toMatchObject({
      thesis: expect.stringContaining("Directory first"),
      version: 1,
    });
    expect(JSON.parse(String(fetchJson.mock.calls[0][1]?.body)).strategy.bets).toBeUndefined();
  });

  it("says the digest still goes out only while memo mail is off", () => {
    const previous = reviewState.review;
    reviewState.review = { ...previous, memo: "" };
    try {
      render(<BoardTodaySection overview={boardOverviewFixture} onOpenReview={vi.fn()} />);
      expect(screen.getByText(/digest still goes out at 07:30/)).toBeTruthy();
      const memoOn = {
        ...boardOverviewFixture,
        settings: {
          ...boardOverviewFixture.settings,
          phase2: { minutesPerWeek: 600, headlineFromTemplate: false, pausedDuties: [], memoMail: true },
        },
      };
      render(<BoardTodaySection overview={memoOn} onOpenReview={vi.fn()} />);
      expect(screen.getAllByText("No memo yet.").length).toBeGreaterThan(0);
    } finally {
      reviewState.review = previous;
    }
  });

  it("adds a bet without sending the cached bets", async () => {
    fetchJson.mockResolvedValueOnce({
      strategy: {
        ...boardOverviewFixture.strategy,
        bets: [
          ...(boardOverviewFixture.strategy?.bets ?? []),
          {
            id: "bet-2",
            hypothesis: "A Saturday filter lifts return visits.",
            metric: "searchClicks",
            target: "40 clicks",
            readOn: "2026-12-20",
            kill: "",
            owner: "",
            next: "",
          },
        ],
        version: 2,
      },
    });
    const { client } = render(<BoardTodaySection overview={boardOverviewFixture} onOpenReview={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Hypothesis"), { target: { value: "A Saturday filter lifts return visits." } });
    fireEvent.change(screen.getByLabelText("Metric"), { target: { value: "searchClicks" } });
    fireEvent.change(screen.getByLabelText("Target"), { target: { value: "40 clicks" } });
    fireEvent.change(screen.getByLabelText("Read on"), { target: { value: "2026-12-20" } });
    fireEvent.click(screen.getByRole("button", { name: "Add bet" }));
    await waitFor(() => {
      const bets = client.getQueryData<BoardOverview>(BOARD_QUERY_KEY)?.strategy?.bets ?? [];
      expect(bets.map((bet) => bet.hypothesis)).toContain("A Saturday filter lifts return visits.");
    });
    expect(screen.getByLabelText("Hypothesis")).toHaveValue("");
    const sent = JSON.parse(String(fetchJson.mock.calls.at(-1)?.[1]?.body)).strategy;
    expect(sent.addBet).toEqual({
      hypothesis: "A Saturday filter lifts return visits.",
      metric: "searchClicks",
      target: "40 clicks",
      readOn: "2026-12-20",
    });
    expect(sent.bets).toBeUndefined();
    expect(sent.version).toBe(1);
  });

  it("reloads strategy after a version conflict", async () => {
    fetchJson.mockRejectedValueOnce(new AdminApiError(409, "{\"message\":\"strategy was updated by someone else\"}"));
    const { client } = render(<BoardTodaySection overview={boardOverviewFixture} onOpenReview={vi.fn()} />);
    const spy = vi.spyOn(client, "invalidateQueries");
    fireEvent.change(screen.getByLabelText("Thesis"), { target: { value: "Directory first." } });
    fireEvent.click(screen.getByRole("button", { name: "Save thesis" }));
    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith({ queryKey: BOARD_QUERY_KEY });
    });
    expect(screen.getByText("Save failed.")).toBeTruthy();
  });
});
