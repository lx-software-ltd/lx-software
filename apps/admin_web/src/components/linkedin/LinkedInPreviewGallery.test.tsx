import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../../lib/apiAdminClient";
import { SAMPLE_LINKEDIN_POSTS, type LinkedInPost } from "../../lib/linkedinModel";
import { LinkedInAttachmentGallery } from "./LinkedInPostAttachments";

vi.mock("../../lib/apiAdminClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/apiAdminClient")>();
  return {
    ...actual,
    adminFetchJson: vi.fn(async () => ({
      contentType: "image/png",
      dataBase64: "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
    })),
  };
});

const fetchMock = vi.mocked(adminFetchJson);

function postWith(extra: number): LinkedInPost {
  return {
    ...SAMPLE_LINKEDIN_POSTS[0],
    media: Array.from({ length: extra }, (_, index) => ({
      mediaId: `med_${(index + 2).toString(16).padStart(12, "0")}`,
      contentType: "image/jpeg",
      caption: "",
    })),
  };
}

function renderPreview(post: LinkedInPost) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <LinkedInAttachmentGallery post={post} preview />
    </QueryClientProvider>,
  );
}

describe("LinkedIn preview collage", () => {
  it("loads the pictures and opens the one that was chosen", async () => {
    const user = userEvent.setup();
    renderPreview(postWith(2));
    await waitFor(() => expect(screen.getAllByRole("img")).toHaveLength(3));
    const pictures = screen.getAllByRole("img");
    expect(pictures[0]).toHaveAttribute("src", expect.stringContaining("data:image/png;base64,"));
    expect(fetchMock).toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Picture 2" }));
    expect(screen.getByRole("dialog", { name: "Picture" })).toBeInTheDocument();
    expect(screen.getByText("2/3")).toBeInTheDocument();
    const next = screen.getByRole("button", { name: "Next picture" });
    const previous = screen.getByRole("button", { name: "Previous picture" });
    expect(previous).toBeEnabled();
    expect(next).toBeEnabled();
    next.focus();
    await user.click(next);
    expect(screen.getByText("3/3")).toBeInTheDocument();
    expect(next).toBeDisabled();
    expect(next).toHaveFocus();
  });

  it("moves with the arrow keys and a swipe, and closes when that picture is gone", async () => {
    const user = userEvent.setup();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const view = render(
      <QueryClientProvider client={client}>
        <LinkedInAttachmentGallery post={postWith(2)} preview />
      </QueryClientProvider>,
    );
    await user.click(await screen.findByRole("button", { name: "Picture 1" }));
    const dialog = screen.getByRole("dialog", { name: "Picture" });
    dialog.focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByText("2/3")).toBeInTheDocument();
    fireEvent.pointerDown(dialog, { clientX: 280 });
    fireEvent.pointerUp(dialog, { clientX: 80 });
    expect(screen.getByText("3/3")).toBeInTheDocument();
    fireEvent.pointerDown(dialog, { clientX: 40 });
    fireEvent.pointerUp(dialog, { clientX: 200 });
    await waitFor(() => expect(screen.getByText("2/3")).toBeInTheDocument());

    const removed = postWith(2);
    view.rerender(
      <QueryClientProvider client={client}>
        <LinkedInAttachmentGallery
          post={{ ...removed, media: removed.media?.slice(1) }}
          preview
        />
      </QueryClientProvider>,
    );
    expect(screen.queryByRole("dialog", { name: "Picture" })).toBeNull();
    expect(screen.getByRole("button", { name: "Picture 1" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Picture 2" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Picture 3" })).toBeNull();
  });

  it("hides pictures after the fourth behind +N", async () => {
    renderPreview(postWith(4));
    expect(await screen.findByRole("button", { name: "Picture 4, 1 more" })).toBeInTheDocument();
    expect(screen.getByText("+1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Picture 5" })).toBeNull();
  });
});
