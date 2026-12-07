import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../../lib/apiAdminClient";
import { LinkedInPostPicture } from "./LinkedInPostPicture";

vi.mock("../../lib/apiAdminClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/apiAdminClient")>();
  return { ...actual, adminFetchJson: vi.fn() };
});

const fetchMock = vi.mocked(adminFetchJson);

function renderPicture(mediaId?: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <LinkedInPostPicture postId="li_clip" mediaId={mediaId} alt="Draft video" version="1" />
    </QueryClientProvider>,
  );
}

describe("LinkedInPostPicture", () => {
  afterEach(() => {
    fetchMock.mockReset();
    vi.restoreAllMocks();
  });

  it("plays a stored video from a blob address on its own line", async () => {
    fetchMock.mockResolvedValue({ contentType: "video/mp4", dataBase64: "YWJj" });
    const created: Blob[] = [];
    vi.spyOn(URL, "createObjectURL").mockImplementation((blob) => {
      created.push(blob as Blob);
      return "blob:clip";
    });
    const revoke = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    const view = renderPicture();
    const video = await screen.findByLabelText("Draft video");
    expect(video.tagName).toBe("VIDEO");
    await waitFor(() => expect(video).toHaveAttribute("src", "blob:clip"));
    expect(video).toHaveClass("d-block");
    expect(video.getAttribute("src")).not.toContain("data:");
    expect(created[0]?.type).toBe("video/mp4");
    expect(new Uint8Array(await created[0].arrayBuffer())).toEqual(new Uint8Array([97, 98, 99]));
    view.unmount();
    expect(revoke).toHaveBeenCalledWith("blob:clip");
  });

  it("shows a stored picture from a blob address on its own line", async () => {
    fetchMock.mockResolvedValue({ contentType: "image/png", dataBase64: "YWI=" });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:still");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    renderPicture();
    const picture = await screen.findByRole("img", { name: "Draft video" });
    expect(picture).toHaveAttribute("src", "blob:still");
    expect(picture).toHaveClass("d-block");
    await waitFor(() => expect(picture.getAttribute("src")).not.toContain("data:"));
    expect(fetchMock).toHaveBeenCalledWith("/v1/admin/lx-software/linkedin/posts/li_clip/image");
  });

  it("asks for an extra picture by its media id", async () => {
    fetchMock.mockResolvedValue({ contentType: "image/jpeg", dataBase64: "YWI=" });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:extra");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    renderPicture("m 2");
    const picture = await screen.findByRole("img", { name: "Draft video" });
    expect(picture).toHaveAttribute("src", "blob:extra");
    expect(fetchMock).toHaveBeenCalledWith("/v1/admin/lx-software/linkedin/posts/li_clip/image?mediaId=m%202");
  });
});
