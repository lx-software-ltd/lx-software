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

  it("sizes a stored video to its own frame", async () => {
    fetchMock.mockResolvedValue({ contentType: "video/mp4", dataBase64: "YWJj" });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:frame");
    renderPicture();
    const video = await screen.findByLabelText("Draft video");
    expect(video).toHaveClass("linkedin-draft-media");
    expect(video).not.toHaveClass("img-fluid");
    expect(video).not.toHaveAttribute("width");
    Object.defineProperty(video, "videoWidth", { configurable: true, value: 1080 });
    Object.defineProperty(video, "videoHeight", { configurable: true, value: 1920 });
    video.dispatchEvent(new Event("loadedmetadata"));
    await waitFor(() => expect(video).toHaveAttribute("width", "1080"));
    expect(video).toHaveAttribute("height", "1920");
    expect(video.style.aspectRatio.replace(/\s/g, "")).toBe("1080/1920");
  });

  it("sizes a stored picture to its own frame", async () => {
    fetchMock.mockResolvedValue({ contentType: "image/png", dataBase64: "YWI=" });
    renderPicture();
    const picture = await screen.findByRole("img", { name: "Draft video" });
    expect(picture).toHaveClass("linkedin-draft-media");
    expect(picture).not.toHaveAttribute("width");
    Object.defineProperty(picture, "naturalWidth", { configurable: true, value: 800 });
    Object.defineProperty(picture, "naturalHeight", { configurable: true, value: 1000 });
    picture.dispatchEvent(new Event("load"));
    await waitFor(() => expect(picture).toHaveAttribute("width", "800"));
    expect(picture).toHaveAttribute("height", "1000");
    expect(picture.style.aspectRatio.replace(/\s/g, "")).toBe("800/1000");
  });

  it("shows a stored picture from a data address on its own line", async () => {
    fetchMock.mockResolvedValue({ contentType: "image/png", dataBase64: "YWI=" });
    const create = vi.spyOn(URL, "createObjectURL");
    renderPicture();
    const picture = await screen.findByRole("img", { name: "Draft video" });
    expect(picture).toHaveAttribute("src", "data:image/png;base64,YWI=");
    expect(picture).toHaveClass("d-block");
    expect(create).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledWith("/v1/admin/lx-software/linkedin/posts/li_clip/image");
  });

  it("shares one blob address between two previews of the same video", async () => {
    fetchMock.mockResolvedValue({ contentType: "video/mp4", dataBase64: "YWJj" });
    const create = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:shared");
    const revoke = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const view = render(
      <QueryClientProvider client={client}>
        <>
          <LinkedInPostPicture postId="li_clip" alt="Draft video" version="1" />
          <LinkedInPostPicture postId="li_clip" alt="Second video" version="1" />
        </>
      </QueryClientProvider>,
    );
    const videos = await screen.findAllByLabelText(/video/);
    expect(videos).toHaveLength(2);
    await waitFor(() => expect(videos[0]).toHaveAttribute("src", "blob:shared"));
    await waitFor(() => expect(videos[1]).toHaveAttribute("src", "blob:shared"));
    expect(create).toHaveBeenCalledTimes(1);
    view.unmount();
    expect(revoke).toHaveBeenCalledTimes(1);
    expect(revoke).toHaveBeenCalledWith("blob:shared");
  });

  it("asks for an extra picture by its media id", async () => {
    fetchMock.mockResolvedValue({ contentType: "image/jpeg", dataBase64: "YWI=" });
    renderPicture("m 2");
    const picture = await screen.findByRole("img", { name: "Draft video" });
    expect(picture).toHaveAttribute("src", "data:image/jpeg;base64,YWI=");
    expect(fetchMock).toHaveBeenCalledWith("/v1/admin/lx-software/linkedin/posts/li_clip/image?mediaId=m%202");
  });
});
