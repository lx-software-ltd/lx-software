import { fireEvent, render as rtlRender, screen, type RenderResult } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { BoardChangeNote, BoardWatch } from "../../lib/boardModel";
import { BoardMarketSection } from "./BoardMarketSection";

function render(ui: React.ReactElement): RenderResult {
  return rtlRender(<MemoryRouter initialEntries={["/siutindei?tab=board&section=market"]}>{ui}</MemoryRouter>);
}

const watches: BoardWatch[] = [
  {
    watchId: "watch-1",
    name: "Kiztopia",
    kind: "competitor",
    urls: [
      "https://kiztopia.example/pricing",
      "http://kiztopia.example/",
      "https://kiztopia.example/hidden",
    ],
  },
  {
    watchId: "watch-note",
    name: "Plain Note",
    kind: "media",
    urls: ["javascript:alert(1)"],
  },
  {
    watchId: "watch-candidate",
    name: "New Kids Lab",
    kind: "candidate",
    urls: ["https://newkidslab.example/"],
    seenWeeks: ["2026-W36"],
  },
];

const changes: BoardChangeNote[] = [
  {
    changeId: "chg-1",
    watchId: "watch-1",
    watchName: "Kiztopia",
    url: "https://kiztopia.example/pricing",
    kind: "pricing",
    summary: "Saturday class price rose from $280 to $320.",
    beforeDigest: "Saturday class $280",
    afterDigest: "Saturday class $320",
  },
];

vi.mock("../../hooks/useBoardMarket", () => ({
  useBoardMarket: () => ({
    watches,
    latestBrief: null,
    changes,
    isLoading: false,
    isError: false,
    error: null,
    add: { isPending: false, error: null, mutate: vi.fn() },
    update: { isPending: false, error: null, mutate: vi.fn() },
    remove: { isPending: false, error: null, mutate: vi.fn() },
  }),
}));

vi.mock("../../hooks/useBoardTasks", () => ({
  useBoardTasks: () => ({
    review: { isPending: false, error: null, mutate: vi.fn() },
    cancel: { isPending: false, error: null, mutate: vi.fn() },
    retry: { isPending: false, error: null, mutate: vi.fn() },
  }),
  useBoardTask: () => ({ data: undefined, isLoading: false, error: null }),
}));

function expectNewTab(name: string, href: string) {
  const links = screen.getAllByRole("link", { name });
  expect(links.length).toBeGreaterThan(0);
  for (const link of links) {
    expect(link).toHaveAttribute("href", href);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  }
  return links[0];
}

describe("BoardMarketSection page links", () => {
  it("opens watchlist pages and the candidate homepage in a new tab", () => {
    render(<BoardMarketSection />);
    expectNewTab("https://kiztopia.example/pricing", "https://kiztopia.example/pricing");
    expectNewTab("http://kiztopia.example/", "http://kiztopia.example/");
    expectNewTab("https://newkidslab.example/", "https://newkidslab.example/");
    expect(screen.queryByRole("link", { name: "https://kiztopia.example/hidden" })).not.toBeInTheDocument();
    expect(screen.queryByText("https://kiztopia.example/hidden")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "javascript:alert(1)" })).not.toBeInTheDocument();
    expect(screen.getAllByText("javascript:alert(1)").length).toBeGreaterThan(0);
  });

  it("keeps the watch editor closed when the page address is clicked", () => {
    render(<BoardMarketSection />);
    const link = expectNewTab("https://kiztopia.example/pricing", "https://kiztopia.example/pricing");
    fireEvent.click(link);
    expect(screen.queryByLabelText("Name")).not.toBeInTheDocument();
  });

  it("still opens the watch editor from the name", () => {
    render(<BoardMarketSection />);
    fireEvent.click(screen.getByText("Kiztopia"));
    expect(screen.getByLabelText("Name")).toBeInTheDocument();
  });

  it("names the competitor on the change note", () => {
    render(<BoardMarketSection />);
    expect(screen.getByText(/Kiztopia · pricing/)).toBeInTheDocument();
    expect(screen.getByText("Saturday class price rose from $280 to $320.")).toBeInTheDocument();
  });

  it("opens a change-note address in a new tab and marks the changed words", () => {
    render(<BoardMarketSection />);
    expectNewTab("https://kiztopia.example/pricing", "https://kiztopia.example/pricing");
    fireEvent.click(screen.getByText("Before / after digest"));
    const before = screen.getByLabelText("Before");
    const after = screen.getByLabelText("After");
    expect(before).toHaveTextContent("Saturday class $280");
    expect(after).toHaveTextContent("Saturday class $320");
    const removed = before.querySelector("[data-change='removed']");
    const added = after.querySelector("[data-change='added']");
    expect(removed).toHaveTextContent("$280");
    expect(removed).toHaveClass("bg-danger");
    expect(added).toHaveTextContent("$320");
    expect(added).toHaveClass("bg-success");
    expect(before.querySelector("[data-change]")?.textContent).toBe("$280");
  });
});
