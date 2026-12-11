import { fireEvent, render as rtlRender, screen, waitFor, type RenderResult } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { boardOverviewFixture } from "../../lib/mock/fixtures";
import { BoardTodaySection } from "./BoardTodaySection";
import { BOARD_QUERY_KEY } from "../../hooks/useBoard";
import type { BoardOverview } from "../../lib/boardModel";

const fetchJson = vi.hoisted(() => vi.fn());
vi.mock("../../lib/apiAdminClient", () => ({
  adminFetchJson: (...args: unknown[]) => fetchJson(...args),
  getAdminApiErrorMessage: () => "Save failed.",
}));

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
    expect(fetchJson).toHaveBeenCalled();
  });
});
