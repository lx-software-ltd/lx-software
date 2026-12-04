import { describe, expect, it } from "vitest";
import {
  canRequestApproval,
  contentStatusLabel,
  creativeView,
  inlineCreativeSrc,
  isSocialPreview,
  socialChannelLabel,
  socialSlotPassed,
  type BoardContentItem,
} from "./social";

const item: BoardContentItem = { contentId: "cnt-1", channel: "facebook", status: "creative" };

describe("contentStatusLabel", () => {
  it("names a rendered item that waits on the owner", () => {
    expect(contentStatusLabel({ ...item, approvalId: "apr-1" })).toBe("awaiting approval");
    expect(contentStatusLabel(item)).toBe("creative");
  });

  it("names a scheduled item the owner approved", () => {
    expect(contentStatusLabel({ ...item, status: "scheduled", approvedAt: "2026-12-02T00:00:00Z" })).toBe(
      "approved, scheduled",
    );
    expect(contentStatusLabel({ ...item, status: "scheduled" })).toBe("scheduled");
    expect(contentStatusLabel({ ...item, status: "published", approvedAt: "2026-12-02T00:00:00Z" })).toBe("published");
  });
});

describe("canRequestApproval", () => {
  it("is offered for items that are not in Approvals", () => {
    expect(canRequestApproval({ ...item, status: "failed", approvalId: "apr-1" })).toBe(true);
    expect(canRequestApproval({ ...item, status: "drafted" })).toBe(true);
    expect(canRequestApproval(item)).toBe(true);
  });

  it("is not offered while an approval is open, after a decision, or for posts made by hand", () => {
    expect(canRequestApproval({ ...item, approvalId: "apr-1" })).toBe(false);
    expect(canRequestApproval({ ...item, status: "scheduled" })).toBe(false);
    expect(canRequestApproval({ ...item, status: "published" })).toBe(false);
    expect(canRequestApproval({ ...item, status: "vetoed" })).toBe(false);
    expect(canRequestApproval({ ...item, status: "failed", channel: "assisted_xiaohongshu" })).toBe(false);
  });
});

describe("social preview helpers", () => {
  it("recognises only the social preview", () => {
    expect(isSocialPreview({ kind: "social" })).toBe(true);
    expect(isSocialPreview({ kind: "email" })).toBe(false);
    expect(isSocialPreview({ error: "gone" })).toBe(false);
    expect(isSocialPreview(undefined)).toBe(false);
  });

  it("labels the channels and falls back to the raw name", () => {
    expect(socialChannelLabel("instagram_story")).toBe("Instagram story");
    expect(socialChannelLabel("threads")).toBe("threads");
  });

  it("paints a data URL and refuses an asset host the page cannot show", () => {
    const inline = "data:image/png;base64,YQ==";
    expect(inlineCreativeSrc({ dataUrl: inline, url: "https://assets.example/a.png" })).toBe(inline);
    expect(inlineCreativeSrc({ url: "data:image/svg+xml,abc" })).toBe("data:image/svg+xml,abc");
    expect(inlineCreativeSrc({ url: "https://assets.example/a.png" })).toBeNull();
    expect(inlineCreativeSrc(undefined)).toBeNull();
  });

  it("shows a failed read as an error and an https url as a link", () => {
    expect(creativeView(undefined)).toEqual({ kind: "pending" });
    expect(creativeView({ error: "The picture could not be loaded." })).toEqual({ kind: "error" });
    expect(creativeView({ url: "https://assets.example/a.png" })).toEqual({
      kind: "link",
      href: "https://assets.example/a.png",
    });
    const inline = "data:image/png;base64,YQ==";
    expect(creativeView({ url: inline, dataUrl: inline })).toEqual({ kind: "image", src: inline, openHref: inline });
  });

  it("treats a missing or unreadable slot as passed, so the owner is warned it publishes now", () => {
    const now = Date.parse("2026-12-02T08:00:00Z");
    expect(socialSlotPassed("2026-12-02T09:00:00Z", now)).toBe(false);
    expect(socialSlotPassed("2026-12-02T07:00:00Z", now)).toBe(true);
    expect(socialSlotPassed("", now)).toBe(true);
  });
});
