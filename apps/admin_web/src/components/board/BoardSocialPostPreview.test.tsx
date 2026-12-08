import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../../lib/apiAdminClient";
import type { BoardApproval, BoardHold, BoardSocialPreview } from "../../lib/boardModel";
import { BoardApprovalsList } from "./BoardApprovalsList";
import { BoardHoldsList } from "./BoardHoldsList";

vi.mock("../../lib/apiAdminClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/apiAdminClient")>();
  return { ...actual, adminFetchJson: vi.fn() };
});

const AHEAD = "2099-01-05T04:00:00.000Z";
const PASSED = "2020-01-05T04:00:00.000Z";

function preview(overrides: Partial<BoardSocialPreview> = {}): BoardSocialPreview {
  return {
    kind: "social",
    contentId: "cnt-9",
    channel: "instagram",
    slotAt: AHEAD,
    caption: "Pottery for ages 4 to 8 on Stanley Main Street.\n\n赤柱大街陶藝班",
    title: "Pottery for ages 4 to 8",
    pillar: "neighbourhood",
    template: "spotlight",
    linkPath: "/en/activities",
    creativeCount: 2,
    ...overrides,
  };
}

function approval(card: BoardSocialPreview, overrides: Partial<BoardApproval> = {}): BoardApproval {
  return {
    approvalId: "apr-post",
    status: "pending",
    personaId: "cmo",
    displayName: "CMO",
    toolId: "content",
    toolLabel: "Content",
    op: "content_publish",
    kind: "write",
    arguments: { contentId: card.contentId, slotAt: card.slotAt, channel: card.channel, reason: "calendar slot" },
    summary: "Publish a calendar item",
    reason: "calendar slot",
    context: { kind: "task" },
    createdAt: "2026-12-02T00:00:00Z",
    updatedAt: "2026-12-02T00:00:00Z",
    preview: card,
    ...overrides,
  };
}

function renderApprovals(row: BoardApproval) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <BoardApprovalsList
        approvals={[row]}
        members={[]}
        isLoading={false}
        isDeciding={false}
        onDecide={vi.fn()}
        onOpenMeeting={vi.fn()}
      />
    </QueryClientProvider>,
  );
}

describe("a Facebook or Instagram post in Approvals", () => {
  beforeEach(() => {
    vi.mocked(adminFetchJson).mockReset();
    vi.mocked(adminFetchJson).mockImplementation(async (path: string) => ({
      url: `https://assets.example${path}`,
      dataUrl: `data:image/png;base64,${btoa(path)}`,
    }));
  });

  it("shows the pictures, the caption, the channel and the slot instead of the argument table", async () => {
    renderApprovals(approval(preview()));

    expect(screen.getByText("Instagram post")).toBeInTheDocument();
    expect(screen.getByText(/Pottery for ages 4 to 8 on Stanley Main Street/)).toBeInTheDocument();
    const picture = await screen.findByAltText("Instagram post picture 1 of 2");
    expect(picture).toHaveAttribute("src", expect.stringMatching(/^data:image\/png;base64,/));
    expect(picture.getAttribute("src")).not.toContain("https://");
    expect(picture.closest("a")).toHaveAttribute("href", expect.stringContaining("https://assets.example"));
    expect(await screen.findByAltText("Instagram post picture 2 of 2")).toBeInTheDocument();
    expect(screen.getByText(/Only the first picture is posted/)).toBeInTheDocument();
    expect(screen.queryByText("contentId")).not.toBeInTheDocument();
  });

  it("shows every slide of a carousel in order and says all of them are posted", async () => {
    renderApprovals(approval(preview({ carousel: true, creativeCount: 6, template: "photo" })));

    for (const slide of [1, 2, 3, 4, 5, 6]) {
      expect(await screen.findByAltText(`Instagram post slide ${slide} of 6`)).toBeInTheDocument();
    }
    const order = screen.getAllByRole("img").map((img) => img.getAttribute("alt"));
    expect(order).toEqual([1, 2, 3, 4, 5, 6].map((slide) => `Instagram post slide ${slide} of 6`));
    expect(screen.getByText("All 6 pictures are posted as one carousel, in this order.")).toBeInTheDocument();
    expect(screen.queryByText(/Only the first picture is posted/)).not.toBeInTheDocument();
  });

  it("does not call two language cards a carousel", async () => {
    renderApprovals(approval(preview({ creativeCount: 6 })));

    expect(await screen.findByAltText("Instagram post picture 4 of 4")).toBeInTheDocument();
    expect(screen.queryByText(/posted as one carousel/)).not.toBeInTheDocument();
    expect(screen.getByText(/Only the first picture is posted/)).toBeInTheDocument();
  });

  it("says approving schedules a post whose slot is still ahead", () => {
    renderApprovals(approval(preview()));

    expect(screen.getByRole("button", { name: "Approve and schedule" })).toBeInTheDocument();
    expect(screen.getByText(/Approving schedules it for the slot/)).toBeInTheDocument();
  });

  it("warns that approving publishes at once when the slot has passed", () => {
    renderApprovals(approval(preview({ channel: "instagram_story", slotAt: PASSED, creativeCount: 1, caption: "" })));

    expect(screen.getByText("Instagram story")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve and publish now" })).toBeInTheDocument();
    expect(screen.getByText(/The slot has passed. Approving publishes it now/)).toBeInTheDocument();
  });

  it("says when the stored picture could not be read", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({ error: "The picture could not be loaded.", key: "0.png" });
    renderApprovals(approval(preview({ creativeCount: 1 })));

    expect(await screen.findByText("The picture could not be loaded.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Open the picture" })).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("does not paint a presigned asset URL, which the page policy blocks", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({ url: "https://assets.example/creative.png", key: "0.png" });
    renderApprovals(approval(preview({ creativeCount: 1 })));

    expect(await screen.findByRole("link", { name: "Open the picture" })).toHaveAttribute(
      "href",
      "https://assets.example/creative.png",
    );
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("tells the owner to render the picture before approving when there is none", () => {
    renderApprovals(approval(preview({ creativeCount: 0 })));

    expect(screen.getByText(/has no picture yet/)).toBeInTheDocument();
    expect(adminFetchJson).not.toHaveBeenCalled();
  });

  it("shows when a decided post goes out", () => {
    renderApprovals(
      approval(preview(), {
        status: "executed",
        decidedAt: "2026-12-02T01:00:00Z",
        result: { ok: true, scheduled: true, holdId: "hold-1", executeAt: AHEAD },
      }),
    );

    fireEvent.click(screen.getByLabelText("Show decided (1)"));

    expect(screen.getByText(/goes out/)).toBeInTheDocument();
    expect(screen.queryByText(/Approving schedules it/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Approve/ })).not.toBeInTheDocument();
  });
});

describe("an approved post waiting for its slot", () => {
  beforeEach(() => {
    vi.mocked(adminFetchJson).mockReset();
    vi.mocked(adminFetchJson).mockResolvedValue({
      url: "https://assets.example/creative.png",
      dataUrl: "data:image/png;base64,YQ==",
    });
  });

  it("is listed with its preview and marked as approved by the owner", async () => {
    const hold: BoardHold = {
      holdId: "hold-1",
      status: "scheduled",
      actionClass: "publish",
      classKey: "publish:instagram",
      personaId: "cmo",
      displayName: "CMO",
      op: "content_publish",
      toolId: "content",
      arguments: { contentId: "cnt-9" },
      summary: "Publish the approved instagram post",
      createdAt: "2026-12-02T00:00:00Z",
      executeAt: AHEAD,
      preview: preview(),
      approvedBy: "owner-sub",
    };
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <BoardHoldsList holds={[hold]} isLoading={false} isVetoing={false} onVeto={vi.fn()} onVetoClass={vi.fn()} />
      </QueryClientProvider>,
    );

    expect(screen.getByText(/approved by you/)).toBeInTheDocument();
    expect(screen.getByText(/Pottery for ages 4 to 8 on Stanley Main Street/)).toBeInTheDocument();
    expect(await screen.findByAltText("Instagram post picture 1 of 2")).toBeInTheDocument();
    expect(screen.queryByText(/Approving schedules it/)).not.toBeInTheDocument();
  });
});
