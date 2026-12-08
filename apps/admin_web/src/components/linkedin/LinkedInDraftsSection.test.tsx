import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { AdminApiError } from "../../lib/apiAdminClient";
import { formatDateTimeHKT } from "../../lib/formatDisplay";
import { postPictureQueryKey } from "../../lib/linkedinAttachments";
import {
  DEFAULT_LINKEDIN_SETTINGS,
  IMAGE_SCENE_MAX,
  LINKEDIN_MIXED_MEDIA_ERROR,
  LINKEDIN_POST_MEDIA_ACCEPT,
  LINKEDIN_TOO_MANY_PICTURES_ERROR,
  SAMPLE_LINKEDIN_POSTS,
  type LinkedInPost,
} from "../../lib/linkedinModel";
import { LinkedInDraftsSection } from "./LinkedInDraftsSection";

const { fitLinkedInImage, uploadImage, deleteImage, draftItems } = vi.hoisted(() => ({
  fitLinkedInImage: vi.fn(async () => ({ contentType: "image/jpeg" as const, dataBase64: "c2hydW5r" })),
  uploadImage: { isPending: false, mutateAsync: vi.fn() },
  deleteImage: { mutate: vi.fn() },
  draftItems: { current: null as LinkedInPost[] | null },
}));

vi.mock("../../lib/fitLinkedInImage", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/fitLinkedInImage")>();
  return { ...actual, fitLinkedInImage };
});

const updatePost = { isPending: false, error: null, mutate: vi.fn(), mutateAsync: vi.fn() };
const starPost = { isPending: false, error: null, mutate: vi.fn(), mutateAsync: vi.fn() };

vi.mock("../../hooks/useLinkedIn", () => ({
  LINKEDIN_BYTES_KEY: ["linkedin-bytes"],
  useLinkedIn: () => ({
    posts: { data: { items: draftItems.current ?? SAMPLE_LINKEDIN_POSTS }, isLoading: false },
    generate: { isPending: false, isError: false, error: null },
    updatePost,
    starPost,
    act: { isPending: false, error: null, mutate: vi.fn(), mutateAsync: vi.fn() },
    createPost: { isPending: false, error: null, mutateAsync: vi.fn() },
    regenerate: { mutate: vi.fn() },
    redrawImage: { isPending: false, mutate: vi.fn(), mutateAsync: vi.fn() },
    rewriteBrief: { isPending: false, mutateAsync: vi.fn() },
    uploadImage,
    deleteImage,
  }),
}));

function renderDrafts(path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider client={client}>
        <LinkedInDraftsSection
          settings={DEFAULT_LINKEDIN_SETTINGS}
          enabled
          defaultModel="mistralai/mistral-large-4-0"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("LinkedIn draft slot", () => {
  afterEach(() => {
    draftItems.current = null;
  });

  it("shows the slot in Hong Kong time, the same way as the calendar", () => {
    const slotAt = "2026-09-28T16:30:00.000Z";
    const label = formatDateTimeHKT(slotAt);
    draftItems.current = [
      { ...SAMPLE_LINKEDIN_POSTS[0], postId: "li_open", slotAt: "" },
      { ...SAMPLE_LINKEDIN_POSTS[0], postId: "li_slotted", status: "approved", slotAt, starred: true },
    ];

    renderDrafts();

    expect(label).toBe("September 29, 2026 at 12:30am HKT");
    const slots = document.querySelectorAll('[data-column="slot"]');
    expect([...slots].map((node) => node.textContent)).toEqual(["—", label]);
    expect(screen.getByText(`Approved · ${label}`)).toBeInTheDocument();
    expect(screen.queryByText(/2026-09-28/)).toBeNull();
    expect(screen.queryByText(/16:30/)).toBeNull();
  });
});

describe("LinkedIn draft stars", () => {
  it("stars a draft without opening the editor", async () => {
    const user = userEvent.setup();
    renderDrafts();

    const star = screen.getByRole("button", { name: "Star draft" });
    expect(star).toHaveAttribute("aria-pressed", "false");
    expect(star).not.toHaveClass("is-on");

    await user.click(star);

    expect(starPost.mutate).toHaveBeenCalledWith({ postId: "li_hook", starred: true });
    expect(screen.queryByLabelText("Post")).toBeNull();
  });
});

describe("LinkedIn new post", () => {
  it("opens the new post editor at the top of the table", async () => {
    const user = userEvent.setup();
    renderDrafts();

    await user.click(screen.getByRole("button", { name: "New post" }));

    const editor = screen.getByLabelText("Post");
    const firstDraft = screen.getByText("A rollback is a design decision.");
    expect(editor.compareDocumentPosition(firstDraft) & Node.DOCUMENT_POSITION_FOLLOWING).toBeGreaterThan(0);
  });
});

describe("LinkedIn draft scene", () => {
  it("allows a scene three times the old 400-character cap", () => {
    renderDrafts("/?linkedin-post=li_hook");
    expect(screen.getByLabelText("Scene")).toHaveAttribute("maxLength", String(IMAGE_SCENE_MAX));
    expect(IMAGE_SCENE_MAX).toBe(1200);
  });

  it("shows the picture under the post text in the preview", () => {
    renderDrafts("/?linkedin-post=li_hook");
    const preview = screen.getByLabelText("Post preview");
    const text = screen.getByText("Write the path back before the path forward.");
    const gallery = preview.querySelector(".linkedin-draft-gallery");
    expect(preview.contains(text)).toBe(true);
    expect(gallery).not.toBeNull();
    expect(text.compareDocumentPosition(gallery as Node) & Node.DOCUMENT_POSITION_FOLLOWING).toBeGreaterThan(0);
    expect(within(preview).queryByRole("button", { name: "Next picture" })).toBeNull();
  });

  it("names the draft model that writes the scene, expression, and caption", () => {
    renderDrafts("/?linkedin-post=li_hook");
    expect(screen.getByText(/by mistralai\/mistral-large-4-0/)).toBeInTheDocument();
  });
});

describe("LinkedIn draft image upload", () => {
  beforeEach(() => {
    draftItems.current = null;
    fitLinkedInImage.mockReset();
    fitLinkedInImage.mockResolvedValue({ contentType: "image/jpeg", dataBase64: "c2hydW5r" });
    uploadImage.mutateAsync.mockReset();
    uploadImage.isPending = false;
    deleteImage.mutate.mockReset();
  });

  it("puts the picture collage under the post text", () => {
    draftItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[0],
        media: [{ mediaId: "med_000000000002", contentType: "image/jpeg", caption: "" }],
      },
    ];
    renderDrafts("/?linkedin-post=li_hook");
    const preview = screen.getByLabelText("Post preview");
    const text = within(preview).getByText("A rollback is a design decision.");
    const collage = within(preview).getByRole("group", { name: "Post pictures" });
    expect(text.compareDocumentPosition(collage) & Node.DOCUMENT_POSITION_FOLLOWING).toBeGreaterThan(0);
    expect(within(preview).getByRole("button", { name: "Picture 2" })).toBeInTheDocument();
    expect(within(preview).queryByRole("button", { name: /Remove/ })).toBeNull();
    expect(screen.getByRole("button", { name: "Remove picture 2" })).toBeInTheDocument();
  });

  it("resizes a JPEG over 1.5 MB and still uploads it", async () => {
    const user = userEvent.setup();
    uploadImage.mutateAsync.mockResolvedValue({});
    renderDrafts("/?linkedin-post=li_hook");

    const bytes = new Uint8Array(1_600_000);
    bytes[0] = 0xff;
    bytes[1] = 0xd8;
    bytes[2] = 0xff;
    const file = new File([bytes], "large.jpg", { type: "image/jpeg" });
    await user.upload(screen.getByLabelText("Pictures or videos"), file);

    expect(screen.queryByText("The image must be under 1.5 MB.")).toBeNull();
    await waitFor(() =>
      expect(uploadImage.mutateAsync).toHaveBeenCalledWith({
        postId: "li_hook",
        contentType: "image/jpeg",
        dataBase64: "c2hydW5r",
      }),
    );
  });

  it("shows Resizing… and blocks another pick until the photo is fitted", async () => {
    const user = userEvent.setup();
    let resolveFit: (value: { contentType: "image/jpeg"; dataBase64: string }) => void = () => {};
    fitLinkedInImage.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveFit = resolve;
        }),
    );
    uploadImage.mutateAsync.mockResolvedValue({});
    renderDrafts("/?linkedin-post=li_hook");

    const input = screen.getByLabelText("Pictures or videos");
    expect(input).toHaveAttribute("multiple");
    expect(input).toHaveAttribute("accept", LINKEDIN_POST_MEDIA_ACCEPT);
    expect(LINKEDIN_POST_MEDIA_ACCEPT).toContain("image/gif");
    expect(LINKEDIN_POST_MEDIA_ACCEPT).toContain("video/quicktime");
    expect(LINKEDIN_POST_MEDIA_ACCEPT).toContain("video/*");
    expect(screen.getByText(/A GIF stays a GIF/)).toBeInTheDocument();
    expect(screen.getByText(/An H.264 MP4 under 3 MB/)).toBeInTheDocument();
    await user.upload(input, new File([new Uint8Array([1])], "large.jpg", { type: "image/jpeg" }));

    expect(await screen.findByText("Resizing…")).toBeInTheDocument();
    expect(input).toBeDisabled();
    expect(uploadImage.mutateAsync).not.toHaveBeenCalled();

    resolveFit({ contentType: "image/jpeg", dataBase64: "c2hydW5r" });
    await waitFor(() => expect(uploadImage.mutateAsync).toHaveBeenCalled());
    await waitFor(() => expect(screen.queryByText("Resizing…")).toBeNull());
    expect(input).toBeEnabled();
  });

  it("shows Preparing… while an iPad video is fitted", async () => {
    draftItems.current = [{ ...SAMPLE_LINKEDIN_POSTS[0], image: undefined }];
    const user = userEvent.setup();
    let resolveFit: (value: { contentType: "video/mp4"; dataBase64: string }) => void = () => {};
    fitLinkedInImage.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveFit = resolve;
        }),
    );
    uploadImage.mutateAsync.mockResolvedValue({});
    renderDrafts("/?linkedin-post=li_hook");

    const input = screen.getByLabelText("Pictures or videos");
    await user.upload(input, new File([new Uint8Array([1])], "IMG_1234.MOV", { type: "" }));

    expect(await screen.findByText(/Preparing…/)).toBeInTheDocument();
    expect(screen.queryByText("Resizing…")).toBeNull();
    resolveFit({ contentType: "video/mp4", dataBase64: "c2hydW5r" });
    await waitFor(() =>
      expect(uploadImage.mutateAsync).toHaveBeenCalledWith({
        postId: "li_hook",
        contentType: "video/mp4",
        dataBase64: "c2hydW5r",
      }),
    );
  });

  it("shows prepare progress and cancel does not surface an error", async () => {
    draftItems.current = [{ ...SAMPLE_LINKEDIN_POSTS[0], image: undefined }];
    const user = userEvent.setup();
    fitLinkedInImage.mockImplementation((_file, _shrink, video) => {
      video?.onProgress?.(0.4);
      return new Promise((_resolve, reject) => {
        video?.signal?.addEventListener("abort", () => {
          reject(Object.assign(new Error("Cancelled."), { name: "VideoPrepareCancelled" }));
        });
      });
    });
    renderDrafts("/?linkedin-post=li_hook");
    await user.upload(
      screen.getByLabelText("Pictures or videos"),
      new File([new Uint8Array([1])], "IMG_1234.MOV", { type: "" }),
    );
    expect(await screen.findByText("Preparing… 40%")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByText(/Preparing…/)).toBeNull());
    expect(screen.queryByText(/Could not attach/)).toBeNull();
    expect(uploadImage.mutateAsync).not.toHaveBeenCalled();
  });

  it("uploads two pictures in the order they were picked", async () => {
    const user = userEvent.setup();
    uploadImage.mutateAsync.mockResolvedValue({});
    renderDrafts("/?linkedin-post=li_hook");

    const first = new File([new Uint8Array([1])], "one.jpg", { type: "image/jpeg" });
    const second = new File([new Uint8Array([2])], "two.jpg", { type: "image/jpeg" });
    await user.upload(screen.getByLabelText("Pictures or videos"), [first, second]);

    await waitFor(() => expect(uploadImage.mutateAsync).toHaveBeenCalledTimes(2));
    expect(fitLinkedInImage.mock.calls.map((call) => (call[0] as File).name)).toEqual(["one.jpg", "two.jpg"]);
  });

  it("removes one extra picture and leaves the drawn picture", async () => {
    const user = userEvent.setup();
    draftItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[0],
        media: [{ mediaId: "med_000000000002", contentType: "image/jpeg", caption: "" }],
      },
    ];
    renderDrafts("/?linkedin-post=li_hook");

    await user.click(screen.getByRole("button", { name: "Remove picture 2" }));

    expect(deleteImage.mutate).toHaveBeenCalledWith({ postId: "li_hook", mediaId: "med_000000000002" });
  });

  it("shows the API message when the upload is refused", async () => {
    const user = userEvent.setup();
    fitLinkedInImage.mockResolvedValue({ contentType: "video/mp4", dataBase64: "c2hydW5r" });
    uploadImage.mutateAsync.mockRejectedValue(
      new AdminApiError(400, JSON.stringify({ message: "That file is not an MP4 video." })),
    );
    draftItems.current = [{ ...SAMPLE_LINKEDIN_POSTS[0], image: undefined }];
    renderDrafts("/?linkedin-post=li_hook");
    await user.upload(
      screen.getByLabelText("Pictures or videos"),
      new File([new Uint8Array([1])], "clip.mp4", { type: "video/mp4" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("That file is not an MP4 video.");
    expect(screen.queryByText("Could not attach the image.")).toBeNull();
    expect(screen.queryByText(/Admin API request failed/)).toBeNull();
  });

  it("refuses a video on a picture draft before uploading", async () => {
    const user = userEvent.setup();
    renderDrafts("/?linkedin-post=li_hook");
    await user.upload(
      screen.getByLabelText("Pictures or videos"),
      new File([new Uint8Array([1])], "clip.mp4", { type: "video/mp4" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(LINKEDIN_MIXED_MEDIA_ERROR);
    expect(fitLinkedInImage).not.toHaveBeenCalled();
    expect(uploadImage.mutateAsync).not.toHaveBeenCalled();
  });

  it("refuses a batch that would pass 20 pictures", async () => {
    const user = userEvent.setup();
    renderDrafts("/?linkedin-post=li_hook");
    const files = Array.from({ length: 20 }, (_, index) => new File([new Uint8Array([1])], `p${index}.jpg`, { type: "image/jpeg" }));
    await user.upload(screen.getByLabelText("Pictures or videos"), files);
    expect(await screen.findByRole("alert")).toHaveTextContent(LINKEDIN_TOO_MANY_PICTURES_ERROR);
    expect(uploadImage.mutateAsync).not.toHaveBeenCalled();
  });

  it("names the files that were attached before a batch stopped", async () => {
    const user = userEvent.setup();
    uploadImage.mutateAsync
      .mockResolvedValueOnce({})
      .mockRejectedValueOnce(new AdminApiError(400, JSON.stringify({ message: "The image is not valid base64." })));
    renderDrafts("/?linkedin-post=li_hook");
    await user.upload(screen.getByLabelText("Pictures or videos"), [
      new File([new Uint8Array([1])], "one.jpg", { type: "image/jpeg" }),
      new File([new Uint8Array([2])], "two.jpg", { type: "image/jpeg" }),
    ]);
    expect(await screen.findByRole("alert")).toHaveTextContent("The image is not valid base64. Attached before this: one.jpg.");
  });

  it("numbers an extra after a picture that is still drawing", async () => {
    const user = userEvent.setup();
    draftItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[0],
        image: { status: "pending", scene: "A desk.", caption: "Wait.", expression: "deadpan", error: "" },
        media: [{ mediaId: "med_000000000002", contentType: "image/jpeg", caption: "" }],
      },
    ];
    renderDrafts("/?linkedin-post=li_hook");
    await user.click(screen.getByRole("button", { name: "Remove picture 2" }));
    expect(deleteImage.mutate).toHaveBeenCalledWith({ postId: "li_hook", mediaId: "med_000000000002" });
  });

  it("keeps an extra picture's bytes key free of the post version", () => {
    expect(postPictureQueryKey("li_hook", "med_000000000002", "2026-12-07T00:00:00Z")).toEqual([
      "linkedin-bytes",
      "post",
      "li_hook",
      "med_000000000002",
    ]);
    expect(postPictureQueryKey("li_hook", "", "2026-12-07T00:00:00Z")).toEqual([
      "linkedin-bytes",
      "post",
      "li_hook",
      "",
      "2026-12-07T00:00:00Z",
    ]);
  });

  it("disables the file input while the upload is in flight", () => {
    uploadImage.isPending = true;
    renderDrafts("/?linkedin-post=li_hook");
    expect(screen.getByLabelText("Pictures or videos")).toBeDisabled();
    expect(screen.getByText("Uploading…")).toBeInTheDocument();
  });
});

function expectAfter(earlier: Node, later: Node) {
  expect(earlier.compareDocumentPosition(later) & Node.DOCUMENT_POSITION_FOLLOWING).toBeGreaterThan(0);
}

describe("LinkedIn preview first comment", () => {
  afterEach(() => {
    draftItems.current = null;
  });

  it("places a stored first comment under the picture", () => {
    draftItems.current = [
      { ...SAMPLE_LINKEDIN_POSTS[0], firstComment: "The path back is in the ticket." },
    ];
    renderDrafts("/?linkedin-post=li_hook");
    const preview = screen.getByLabelText("Post preview");
    const gallery = preview.querySelector(".linkedin-draft-gallery");
    const text = within(preview).getByText("A rollback is a design decision.");
    const comment = within(preview).getByText("First comment: The path back is in the ticket.");
    expect(gallery).not.toBeNull();
    expectAfter(text, gallery as Node);
    expectAfter(gallery as Node, comment);
  });

  it("places a stored first comment under the video", () => {
    draftItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[0],
        firstComment: "The clip is 12 seconds.",
        image: { contentType: "video/mp4", status: "ready", caption: "The lift doors" },
      },
    ];
    renderDrafts("/?linkedin-post=li_hook");
    const preview = screen.getByLabelText("Post preview");
    const gallery = preview.querySelector(".linkedin-draft-gallery");
    const comment = within(preview).getByText("First comment: The clip is 12 seconds.");
    expect(gallery).not.toBeNull();
    expectAfter(gallery as Node, comment);
  });

  it("places a typed first comment under several pictures", async () => {
    const user = userEvent.setup();
    draftItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[0],
        media: [{ mediaId: "med_000000000002", contentType: "image/jpeg", caption: "" }],
      },
    ];
    renderDrafts("/?linkedin-post=li_hook");
    await user.type(screen.getByLabelText("First comment"), "Both frames.");
    const preview = screen.getByLabelText("Post preview");
    const collage = within(preview).getByRole("group", { name: "Post pictures" });
    const comment = within(preview).getByText("First comment: Both frames.");
    expectAfter(collage, comment);
  });

  it("hides the comment line when the first comment is empty", () => {
    renderDrafts("/?linkedin-post=li_hook");
    expect(within(screen.getByLabelText("Post preview")).queryByText(/^First comment:/)).toBeNull();
  });

  it("keeps a first comment under the text when there is no media", () => {
    draftItems.current = [
      { ...SAMPLE_LINKEDIN_POSTS[0], firstComment: "No picture on this one.", image: undefined },
    ];
    renderDrafts("/?linkedin-post=li_hook");
    const preview = screen.getByLabelText("Post preview");
    const text = within(preview).getByText("A rollback is a design decision.");
    const comment = within(preview).getByText("First comment: No picture on this one.");
    expect(preview.querySelector(".linkedin-draft-gallery")).toBeNull();
    expectAfter(text, comment);
  });
});
