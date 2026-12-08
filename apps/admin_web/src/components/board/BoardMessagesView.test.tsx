import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { BoardMessageStatus } from "../../hooks/useBoardMessages";
import { BoardMessagesView } from "./BoardMessagesView";

const mocks = vi.hoisted(() => ({
  media: vi.fn(),
  read: vi.fn(),
  connect: vi.fn(),
  sync: vi.fn(),
  subscribe: vi.fn(),
  login: vi.fn(),
  signup: vi.fn(),
  resetConnect: vi.fn(),
  connectError: null as Error | null,
  whatsapp: {} as Record<string, unknown>,
  lastDelivery: {} as BoardMessageStatus["lastDelivery"],
  pageSubscribed: false,
}));

const idle = { isPending: false, isSuccess: false, error: null };

vi.mock("../../hooks/useBoardMessages", () => ({
  fetchBoardMessageMediaUrl: mocks.media,
  useBoardMessages: (channel: string) => ({
    isLoading: false,
    error: null,
    data: {
      threads: [
        {
          threadId: "thread-1",
          channel: "whatsapp",
          displayName: "Harbour Club",
          phone: "85255500100",
          lastText: "Saturday 9am",
          lastDirection: "in",
          lastMessageAt: "2026-11-18T08:00:00.000Z",
          unread: true,
          messageCount: 1,
          prospectId: "",
        },
        {
          threadId: "thread-2",
          channel: "instagram",
          displayName: "",
          handle: "tidepool",
          phone: "",
          lastText: "Hello",
          lastDirection: "in",
          lastMessageAt: "2026-11-17T08:00:00.000Z",
          unread: false,
          messageCount: 1,
          prospectId: "",
        },
        {
          threadId: "thread-3",
          channel: "page",
          displayName: "Tide Pool Studio",
          phone: "",
          lastText: "Do you list holiday camps?",
          lastDirection: "in",
          lastMessageAt: "2026-11-17T03:00:00.000Z",
          unread: false,
          messageCount: 1,
          prospectId: "",
        },
      ].filter((thread) => channel === "all" || thread.channel === channel),
    },
  }),
  useBoardMessageThread: (threadId: string | null) => ({
    error: null,
    data: threadId
      ? {
          thread: { threadId },
          messages: [
            {
              messageId: "m-1",
              receivedAt: "2026-11-18T08:00:00.000Z",
              direction: "in",
              text: "",
              senderName: "Harbour Club",
              attachments: [
                { kind: "image", mime: "image/jpeg", stored: true, ref: "abc-0" },
                { kind: "document", mime: "application/pdf", name: "timetable.pdf", ref: "abc-1" },
              ],
            },
          ],
        }
      : undefined,
  }),
  useBoardMessageStatus: () => ({
    error: null,
    data: {
      configured: true,
      pageSet: true,
      whatsappSet: true,
      unreadCount: 1,
      lastDelivery: mocks.lastDelivery,
      pageSubscribed: mocks.pageSubscribed,
      whatsapp: mocks.whatsapp,
    } as unknown as BoardMessageStatus,
  }),
  useBoardMessageRead: () => ({ ...idle, mutate: mocks.read }),
  useBoardWhatsAppConnect: () => ({ ...idle, error: mocks.connectError, mutate: mocks.connect, reset: mocks.resetConnect }),
  useBoardWhatsAppSync: () => ({ ...idle, mutate: mocks.sync, reset: vi.fn() }),
  useBoardPageSubscribe: () => ({ ...idle, mutate: mocks.subscribe }),
}));

vi.mock("../../lib/board/metaSignup", () => ({
  loadFacebookSdk: () => Promise.resolve({ init: vi.fn(), login: mocks.login }),
  startWhatsAppSignup: () => mocks.signup(),
}));

const stored = new Map<string, string>();

const connected = {
  connected: true,
  phoneNumberId: "222",
  wabaId: "111",
  displayPhoneNumber: "+852 5550 0100",
  verifiedName: "Example Listings",
  onBusinessApp: true,
  historyDeclined: false,
  disconnectedAt: "",
  sync: { done: false },
};

function renderView() {
  render(<BoardMessagesView errorText={(err) => (err instanceof Error ? err.message : null)} />);
}

describe("BoardMessagesView", () => {
  beforeEach(() => {
    vi.useRealTimers();
    Object.values(mocks).forEach((mock) => {
      if (typeof mock === "function") mock.mockReset();
    });
    mocks.signup.mockResolvedValue({ kind: "finished", wabaId: "111", phoneNumberId: "222" });
    mocks.connectError = null;
    mocks.whatsapp = { ...connected };
    mocks.lastDelivery = {};
    mocks.pageSubscribed = false;
    // Newer Node versions define their own localStorage, which hides jsdom's.
    stored.clear();
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: {
        getItem: (key: string) => stored.get(key) ?? null,
        setItem: (key: string, value: string) => void stored.set(key, value),
      },
    });
    // jsdom has no modal dialogs.
    HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
      this.open = false;
    };
  });

  it("opens a photo in a new tab through the media route", async () => {
    const tab = { opener: {} as unknown, location: { href: "" }, close: vi.fn() };
    const open = vi.spyOn(window, "open").mockReturnValue(tab as unknown as Window);
    mocks.media.mockResolvedValue({ url: "https://files.example.com/photo.jpg?sig=1" });
    renderView();

    fireEvent.click(screen.getByRole("button", { name: /Harbour Club/ }));
    expect(mocks.read).toHaveBeenCalledWith("thread-1");
    fireEvent.click(screen.getByRole("button", { name: "Open photo" }));

    expect(open).toHaveBeenCalledWith("about:blank", "_blank");
    await waitFor(() => expect(tab.location.href).toBe("https://files.example.com/photo.jpg?sig=1"));
    expect(mocks.media).toHaveBeenCalledWith("thread-1", "abc-0");
    expect(tab.opener).toBeNull();
    open.mockRestore();
  });

  it("closes the tab and says why when Meta no longer serves the file", async () => {
    const tab = { opener: null, location: { href: "" }, close: vi.fn() };
    const open = vi.spyOn(window, "open").mockReturnValue(tab as unknown as Window);
    mocks.media.mockRejectedValue(new Error("This file is no longer available from Meta."));
    renderView();

    fireEvent.click(screen.getByRole("button", { name: /Harbour Club/ }));
    fireEvent.click(screen.getByRole("button", { name: "Open document: timetable.pdf" }));

    expect(await screen.findByText("This file is no longer available from Meta.")).toBeInTheDocument();
    expect(tab.close).toHaveBeenCalled();
    open.mockRestore();
  });

  it("names a thread that has no display name by its handle", () => {
    renderView();
    const row = screen.getByRole("button", { name: /@tidepool/ });
    expect(row).toHaveTextContent("Instagram");
    expect(row.querySelector(".bi-instagram")).not.toBeNull();
    expect(screen.getByRole("button", { name: /Harbour Club/ }).querySelector(".bi-whatsapp")).not.toBeNull();
    expect(screen.getByRole("button", { name: /Tide Pool Studio/ }).querySelector(".bi-facebook")).not.toBeNull();
  });

  it("filters threads with the same chips Mail uses, and an icon before each channel name", () => {
    renderView();
    const all = screen.getByRole("button", { name: "All" });
    const whatsapp = screen.getByRole("button", { name: "WhatsApp" });
    expect(all).toHaveClass("btn-sm", "btn-secondary");
    expect(whatsapp).toHaveClass("btn-sm", "btn-outline-secondary");
    expect(whatsapp.querySelector(".bi-whatsapp")).not.toBeNull();
    expect(screen.getByRole("button", { name: "Facebook" }).querySelector(".bi-facebook")).not.toBeNull();
    expect(screen.getByRole("button", { name: "Instagram" }).querySelector(".bi-instagram")).not.toBeNull();
    expect(document.querySelector(".btn-group")).toBeNull();

    fireEvent.click(whatsapp);
    expect(whatsapp).toHaveClass("btn-secondary");
    expect(screen.getByRole("button", { name: /Harbour Club/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /@tidepool/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Tide Pool Studio/ })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Facebook" }));
    expect(screen.getByRole("button", { name: /Tide Pool Studio/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Harbour Club/ })).not.toBeInTheDocument();
  });

  it("asks before the one-time history import", () => {
    renderView();
    fireEvent.click(screen.getByRole("button", { name: "Import history" }));
    expect(mocks.sync).not.toHaveBeenCalled();

    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("only within 24 hours of connecting");
    fireEvent.click(within(dialog).getByRole("button", { name: "Import history" }));
    expect(mocks.sync).toHaveBeenCalledTimes(1);
  });

  it("offers a retry and shows the saved reason when a step of the import failed", () => {
    mocks.whatsapp = {
      ...connected,
      sync: { startedAt: "2026-11-18T09:00:00.000Z", done: false, history: { ok: false, error: "Meta refused the history request" } },
    };
    renderView();
    expect(screen.getByRole("button", { name: "Retry history import" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Last attempt: Meta refused the history request");
  });

  it("explains a history import Meta refused because the number was not onboarded", () => {
    mocks.whatsapp = {
      ...connected,
      sync: {
        startedAt: "2026-11-18T09:00:00.000Z",
        done: false,
        contacts: {
          ok: false,
          error:
            'Meta Graph 400: {"error":{"message":"This API is only available to WhatsApp Business App phone numbers onboarded on to WhatsApp Business Platform","code":131000,"type":"OAuthException","error_subcode":10,"fbtrace_id":"trace-1"}}',
        },
      },
    };
    renderView();
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Last attempt:");
    expect(alert).toHaveTextContent("Offboard it in WhatsApp Manager");
    expect(alert).not.toHaveTextContent("fbtrace");
    expect(alert).not.toHaveTextContent("OAuthException");
  });

  it("keeps a refused connect and a closed WhatsApp window on screen", async () => {
    mocks.signup.mockResolvedValue({ kind: "cancelled", step: "" });
    mocks.connectError = new Error("Meta does not list that phone number");
    mocks.whatsapp = { ...connected, connected: false, displayPhoneNumber: "" };
    renderView();
    expect(screen.getByRole("alert")).toHaveTextContent("Meta does not list that phone number");

    fireEvent.change(screen.getByLabelText("Meta app id"), { target: { value: "123456789" } });
    fireEvent.change(screen.getByLabelText("Signup configuration id"), { target: { value: "987654321" } });
    await waitFor(() => expect(screen.getByRole("button", { name: "Connect WhatsApp" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Connect WhatsApp" }));
    expect(await screen.findByText(/Meta's window was closed/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Connect WhatsApp" }));
    expect(await screen.findByText(/Meta's window was closed/)).toBeInTheDocument();
    expect(screen.getByText("Meta does not list that phone number")).toBeInTheDocument();
    expect(screen.getAllByRole("alert")).toHaveLength(2);
  });

  it("puts messages on white cards and shows the received time from status", () => {
    mocks.lastDelivery = { instagram: "2026-11-17T08:00:00.000Z" };
    renderView();
    expect(screen.getByRole("heading", { name: "WhatsApp" }).closest(".card")).not.toBeNull();
    expect(screen.getByRole("button", { name: /Harbour Club/ }).closest(".board-messages .card")).not.toBeNull();
    const received = screen.getByText("Last message received").closest("dl");
    expect(received).toHaveTextContent("Facebook: none yet");
    expect(received).toHaveTextContent("Instagram:");
    expect(received).toHaveTextContent("November 17, 2026");
    expect(received).toHaveTextContent("WhatsApp: none yet");
  });

  it("hides the import once Meta accepted it", () => {
    mocks.whatsapp = { ...connected, sync: { startedAt: "2026-11-18T09:00:00.000Z", done: true } };
    renderView();
    expect(screen.queryByRole("button", { name: /history import|Import history/ })).not.toBeInTheDocument();
    expect(screen.getByText(/History import requested/)).toBeInTheDocument();
  });

  it("warns when Meta says the number is not on the Business app", () => {
    mocks.whatsapp = { ...connected, onBusinessApp: false };
    renderView();
    expect(screen.getByText(/not linked to the WhatsApp Business app/)).toBeInTheDocument();
  });

  it("connects with the ids Meta's signup window reports", async () => {
    mocks.whatsapp = { ...connected, connected: false, displayPhoneNumber: "" };
    renderView();
    const button = screen.getByRole("button", { name: "Connect WhatsApp" });
    expect(button).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Meta app id"), { target: { value: "123456789" } });
    fireEvent.change(screen.getByLabelText("Signup configuration id"), { target: { value: "987654321" } });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);

    await waitFor(() => expect(mocks.connect).toHaveBeenCalledWith({ wabaId: "111", phoneNumberId: "222" }));
    expect(JSON.parse(stored.get("board.messages.metaSignup") ?? "{}")).toEqual({ appId: "123456789", configId: "987654321" });
  });

  it("subscribes the Page on request", () => {
    renderView();
    fireEvent.click(screen.getByRole("button", { name: "Subscribe Page" }));
    expect(mocks.subscribe).toHaveBeenCalledTimes(1);
  });

  it("keeps Subscribe Page available when the Page is already subscribed", () => {
    mocks.pageSubscribed = true;
    renderView();
    const button = screen.getByRole("button", { name: "Subscribe Page" });
    expect(button).toBeEnabled();
    const statement = screen.getByText(/This Page is subscribed/);
    expect(statement).toHaveClass("fw-bold");
    expect(statement).not.toHaveClass("text-muted");
    expect(screen.getByText(/Safe to run again/)).toBeInTheDocument();
    fireEvent.click(button);
    expect(mocks.subscribe).toHaveBeenCalledTimes(1);
  });
});
