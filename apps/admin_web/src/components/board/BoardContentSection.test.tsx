import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../../lib/apiAdminClient";
import { canDeletePost, type BoardContentItem } from "../../lib/boardModel";
import { ContentDrawer } from "./BoardContentSection";

vi.mock("../../lib/apiAdminClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/apiAdminClient")>();
  return { ...actual, adminFetchJson: vi.fn() };
});

const published: BoardContentItem = {
  contentId: "cnt-fb",
  status: "published",
  channel: "facebook",
  pillar: "neighbourhood",
  slotAt: "2026-11-06T02:00:00Z",
  copyZh: "赤柱",
  platformPostId: "122111322747512744",
};

function renderDrawer(item: BoardContentItem, onDeletePost = vi.fn()) {
  render(
    <ContentDrawer
      item={item}
      error={null}
      onClose={vi.fn()}
      onSave={vi.fn()}
      onRender={vi.fn()}
      onDeletePost={onDeletePost}
    />,
  );
  return onDeletePost;
}

describe("canDeletePost", () => {
  it("is true only for a post the board published", () => {
    expect(canDeletePost(published)).toBe(true);
    expect(canDeletePost({ ...published, status: "scheduled" })).toBe(false);
    expect(canDeletePost({ ...published, platformPostId: "manual" })).toBe(false);
    expect(canDeletePost({ ...published, platformPostId: undefined })).toBe(false);
  });
});

describe("ContentDrawer delete post", () => {
  it("hides the button for scheduled items", () => {
    renderDrawer({ ...published, status: "scheduled", platformPostId: undefined });
    expect(screen.queryByRole("button", { name: "Delete post" })).toBeNull();
  });

  it("asks for confirmation before deleting a Facebook post", () => {
    const onDeletePost = renderDrawer(published);
    expect(screen.getByText(/post 122111322747512744/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Delete post" }));
    expect(onDeletePost).not.toHaveBeenCalled();
    expect(screen.getByText(/Removes the post from the Facebook Page/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));
    expect(onDeletePost).toHaveBeenCalledTimes(1);
  });

  it("explains that Instagram posts cannot be deleted through the API", () => {
    const onDeletePost = renderDrawer({ ...published, channel: "instagram", platformPostId: "ig-1" });
    fireEvent.click(screen.getByRole("button", { name: "Delete post" }));
    expect(screen.getByText(/Instagram does not allow deleting/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Confirm delete" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Delete post" })).toBeTruthy();
    expect(onDeletePost).not.toHaveBeenCalled();
  });

  it("shows the removed post id after deletion", () => {
    renderDrawer({ ...published, status: "vetoed", platformPostId: "", deletedPostId: "122111322747512744" });
    expect(screen.getByText(/deleted post 122111322747512744/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Delete post" })).toBeNull();
  });
});

describe("ContentDrawer approval state", () => {
  function renderWaiting(item: BoardContentItem) {
    const onRequestApproval = vi.fn();
    render(
      <ContentDrawer
        item={item}
        error={null}
        onClose={vi.fn()}
        onSave={vi.fn()}
        onRender={vi.fn()}
        onDeletePost={vi.fn()}
        onRequestApproval={onRequestApproval}
      />,
    );
    return onRequestApproval;
  }

  it("says an item in Approvals is not posted until the owner approves it", () => {
    renderWaiting({ ...published, status: "creative", platformPostId: undefined, approvalId: "apr-7" });
    expect(screen.getByText(/awaiting approval/)).toBeTruthy();
    expect(screen.getByText(/Nothing is posted until you approve it. It waits in Approvals as apr-7/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Send for approval" })).toBeNull();
  });

  it("shows why an item failed and sends it back to Approvals on request", () => {
    const onRequestApproval = renderWaiting({
      ...published,
      status: "failed",
      platformPostId: undefined,
      lastError: "changed after the founder approved it; approve it again",
    });
    expect(screen.getByText(/changed after the founder approved it/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Send for approval" }));
    expect(onRequestApproval).toHaveBeenCalledTimes(1);
  });
});

describe("ContentDrawer picture", () => {
  const withPicture: BoardContentItem = {
    ...published,
    status: "scheduled",
    platformPostId: undefined,
    creativeKeys: ["0.png"],
  };

  beforeEach(() => {
    vi.mocked(adminFetchJson).mockReset();
  });

  it("shows the inline picture", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({ url: "data:image/png;base64,YQ==", dataUrl: "data:image/png;base64,YQ==" });
    renderDrawer(withPicture);
    expect(await screen.findByAltText("Creative preview")).toHaveAttribute("src", "data:image/png;base64,YQ==");
  });

  it("links a presigned url instead of leaving the row blank", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({ url: "https://assets.example/a.png" });
    renderDrawer(withPicture);
    expect(await screen.findByRole("link", { name: "Open the picture" })).toHaveAttribute(
      "href",
      "https://assets.example/a.png",
    );
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("says a carousel has more slides than the one shown", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({ dataUrl: "data:image/jpeg;base64,YQ==" });
    const slides = [{ template: "photo" }, { template: "photo" }, { template: "guide" }];
    renderDrawer({ ...withPicture, channel: "instagram", slides, creativeKeys: ["0.jpg", "1.jpg", "2.jpg"] });
    expect(await screen.findByAltText("Creative preview")).toBeInTheDocument();
    expect(screen.getByText(/A carousel of 3 slides/)).toBeInTheDocument();
  });

  it("does not call a single card a carousel", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({ dataUrl: "data:image/png;base64,YQ==" });
    renderDrawer({ ...withPicture, channel: "instagram" });
    expect(await screen.findByAltText("Creative preview")).toBeInTheDocument();
    expect(screen.queryByText(/A carousel of/)).toBeNull();
  });

  it("says when the stored picture could not be read", async () => {
    vi.mocked(adminFetchJson).mockResolvedValue({ error: "The picture could not be loaded." });
    renderDrawer(withPicture);
    expect(await screen.findByText("The picture could not be loaded.")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Open the picture" })).toBeNull();
  });
});
