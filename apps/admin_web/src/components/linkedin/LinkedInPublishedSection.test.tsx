import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, useSearchParams } from "react-router-dom";
import { SAMPLE_LINKEDIN_POSTS, type LinkedInPost } from "../../lib/linkedinModel";
import { LinkedInPublishedSection } from "./LinkedInPublishedSection";

const { postedItems, markPosted, writesEnabled, postsError } = vi.hoisted(() => ({
  postedItems: { current: null as LinkedInPost[] | null },
  markPosted: { isPending: false, error: null as Error | null, mutate: vi.fn(), mutateAsync: vi.fn() },
  writesEnabled: { current: true },
  postsError: { current: false },
}));

vi.mock("../../hooks/useLinkedIn", () => ({
  useLinkedIn: () => ({
    posts: {
      data: { items: postedItems.current ?? SAMPLE_LINKEDIN_POSTS },
      isLoading: false,
      isError: postsError.current,
    },
    overview: { data: { enabled: writesEnabled.current } },
    markPosted,
  }),
}));

function SearchProbe() {
  const [params] = useSearchParams();
  return <output>{params.toString()}</output>;
}

function renderPosted(path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider client={client}>
        <LinkedInPublishedSection />
        <SearchProbe />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

function installDialog() {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.open = false;
  };
}

describe("LinkedIn posted reach", () => {
  afterEach(() => {
    postedItems.current = null;
    writesEnabled.current = true;
    postsError.current = false;
    markPosted.mutateAsync.mockReset();
    markPosted.error = null;
  });

  it("groups impression thousands with a comma", () => {
    renderPosted();
    expect(screen.getByText("4 reactions · 1 comments · 30,000 impressions")).toBeInTheDocument();
    expect(screen.queryByText(/30000 impressions/)).toBeNull();
  });

  it("groups every reach figure", () => {
    postedItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[1],
        postId: "li_big",
        metrics: { reactions: 1200, comments: 3400, impressions: 26498 },
      },
    ];
    renderPosted();
    expect(screen.getByText("1,200 reactions · 3,400 comments · 26,498 impressions")).toBeInTheDocument();
  });

  it("omits impressions when they are missing", () => {
    postedItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[1],
        postId: "li_no_impressions",
        metrics: { reactions: 4, comments: 1, impressions: null },
      },
    ];
    renderPosted();
    expect(screen.getByText("4 reactions · 1 comments")).toBeInTheDocument();
    expect(screen.queryByText(/impressions/)).toBeNull();
  });

  it("omits reactions that were never read", () => {
    postedItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[1],
        postId: "li_impressions_only",
        metrics: { impressions: 26498, reactions: null, comments: null },
      },
    ];
    renderPosted();
    expect(screen.getByText("26,498 impressions")).toBeInTheDocument();
    expect(screen.queryByText(/reactions/)).toBeNull();
  });

  it("omits a profile zero that was never read", () => {
    postedItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[1],
        postId: "li_placeholder_zero",
        channel: "profile",
        metrics: { impressions: 26498, reactions: 0, comments: 0 },
      },
    ];
    renderPosted();
    expect(screen.getByText("26,498 impressions")).toBeInTheDocument();
    expect(screen.queryByText(/reactions/)).toBeNull();
    expect(screen.queryByText(/comments/)).toBeNull();
  });

  it("shows a profile zero after that count was read", () => {
    postedItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[1],
        postId: "li_read_zero",
        channel: "profile",
        metrics: {
          impressions: 10,
          reactions: 0,
          comments: 2,
          reactionReadAt: "2026-11-01T00:00:00.000Z",
          commentReadAt: "2026-11-01T00:00:00.000Z",
        },
      },
    ];
    renderPosted();
    expect(screen.getByText("0 reactions · 2 comments · 10 impressions")).toBeInTheDocument();
  });

  it("shows a read reaction when the comment was not read", () => {
    postedItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[1],
        postId: "li_reaction_only",
        channel: "profile",
        metrics: { impressions: 10, reactions: 5, comments: 0, reactionReadAt: "2026-11-01T00:00:00.000Z" },
      },
    ];
    renderPosted();
    expect(screen.getByText("5 reactions · 10 impressions")).toBeInTheDocument();
    expect(screen.queryByText(/comments/)).toBeNull();
  });

  it("shows a page zero from the posting app", () => {
    postedItems.current = [
      {
        ...SAMPLE_LINKEDIN_POSTS[1],
        postId: "li_page_zero",
        channel: "page",
        metrics: { impressions: 10, reactions: 0, comments: 0 },
      },
    ];
    renderPosted();
    expect(screen.getByText("0 reactions · 0 comments · 10 impressions")).toBeInTheDocument();
  });
});

describe("LinkedIn posted URL", () => {
  afterEach(() => {
    postedItems.current = null;
    writesEnabled.current = true;
    postsError.current = false;
    markPosted.mutateAsync.mockReset();
    markPosted.error = null;
  });

  it("saves a share address and refuses an activity link", async () => {
    const user = userEvent.setup();
    markPosted.mutateAsync.mockResolvedValue({});
    renderPosted();
    await user.click(screen.getByRole("button", { name: "Update LinkedIn URL", hidden: true }));
    const field = screen.getByLabelText("LinkedIn URL");
    expect(field).toHaveValue("https://www.linkedin.com/feed/update/urn:li:share:1");
    expect(screen.getByRole("button", { name: "Update URL" })).toBeDisabled();
    await user.clear(field);
    await user.type(field, "https://www.linkedin.com/posts/example-member_activity-7123456789012345678-Ab12");
    await user.click(screen.getByRole("button", { name: "Update URL" }));
    expect(screen.getByRole("alert")).toHaveTextContent("urn:li:share:");
    expect(markPosted.mutateAsync).not.toHaveBeenCalled();
    await user.clear(field);
    await user.type(field, "https://www.linkedin.com/feed/update/urn%3Ali%3AugcPost%3A9");
    await user.click(screen.getByRole("button", { name: "Update URL" }));
    await waitFor(() =>
      expect(markPosted.mutateAsync).toHaveBeenCalledWith({
        postId: "li_posted",
        url: "https://www.linkedin.com/feed/update/urn%3Ali%3AugcPost%3A9",
      }),
    );
  });

  it("asks before leaving a changed address", async () => {
    installDialog();
    const user = userEvent.setup();
    postedItems.current = [
      SAMPLE_LINKEDIN_POSTS[1],
      {
        ...SAMPLE_LINKEDIN_POSTS[1],
        postId: "li_other",
        body: "Another live post.\n\nStill up.",
        platform: { url: "https://www.linkedin.com/feed/update/urn:li:share:2", publishedAt: "2026-09-30T00:30:00.000Z", urn: "urn:li:share:2" },
      },
    ];
    renderPosted();
    await user.click(screen.getByText("The review that caught the outage started with one question."));
    const field = screen.getByLabelText("LinkedIn URL");
    await user.clear(field);
    await user.type(field, "https://www.linkedin.com/feed/update/urn:li:share:8");
    await user.click(screen.getByText("Another live post."));
    expect(screen.getByRole("dialog", { name: "Discard unsaved edits?" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Keep editing" }));
    expect(screen.getByLabelText("LinkedIn URL")).toHaveValue("https://www.linkedin.com/feed/update/urn:li:share:8");
    await user.click(screen.getByText("Another live post."));
    await user.click(screen.getByRole("button", { name: "Discard" }));
    expect(screen.getByLabelText("LinkedIn URL")).toHaveValue("https://www.linkedin.com/feed/update/urn:li:share:2");
  });

  it("drops an unknown posted-row id", async () => {
    renderPosted("/?linkedin-posted=missing");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(""));
    expect(screen.queryByLabelText("LinkedIn URL")).toBeNull();
  });

  it("keeps an open row when the posts request fails", async () => {
    postsError.current = true;
    renderPosted("/?linkedin-posted=li_posted");
    expect(screen.getByLabelText("LinkedIn URL")).toBeInTheDocument();
  });
});
