import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BoardAsksPanel, type ReviewFront } from "./BoardAsksPanel";

function renderPanel(review: ReviewFront) {
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <BoardAsksPanel review={review} />
    </QueryClientProvider>,
  );
}

describe("BoardAsksPanel", () => {
  it("shows the scoreboard above the asks", () => {
    renderPanel({
      date: "2026-12-11",
      scoreboard: "Web sessions, last 7 days: 32. Target: none. Pace: no target.\nSearch clicks: needs D5.",
      openAsks: [{ id: "ask-1", ask: "Send the batch" }],
    });
    const score = screen.getByText("Web sessions, last 7 days: 32. Target: none. Pace: no target.");
    const search = screen.getByText("Search clicks: needs D5.");
    const ask = screen.getByText("Send the batch");
    expect(score.compareDocumentPosition(ask) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(search).toBeTruthy();
    expect(screen.getByRole("region", { name: "Daily review" })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Scoreboard" })).toBeNull();
  });

  it("keeps two identical scoreboard lines", () => {
    renderPanel({
      date: "2026-12-11",
      scoreboard: "Same line.\nSame line.",
    });
    expect(screen.getAllByText("Same line.")).toHaveLength(2);
  });
});
