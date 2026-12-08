import { beforeEach, describe, expect, it } from "vitest";
import type { BoardApproval, BoardContentItem, BoardHold } from "../../boardModel";
import { mockAdminFetch, resetAdminMockState } from "../mockAdminApi";

const BOARD = "/v1/admin/siutindei/board";

async function getJson<T>(path: string): Promise<T> {
  return (await (await mockAdminFetch(path)).json()) as T;
}

async function post(path: string, body: unknown = {}): Promise<Response> {
  return mockAdminFetch(path, { method: "POST", body: JSON.stringify(body) });
}

async function contentItem(contentId: string): Promise<BoardContentItem | undefined> {
  const { items } = await getJson<{ items: BoardContentItem[] }>(`${BOARD}/content`);
  return items.find((row) => row.contentId === contentId);
}

describe("mock founder gate for posts", () => {
  beforeEach(() => {
    resetAdminMockState();
  });

  it("lists posts waiting for approval with a social preview and a picture", async () => {
    const { approvals } = await getJson<{ approvals: BoardApproval[] }>(`${BOARD}/approvals`);
    const feed = approvals.find((row) => row.approvalId === "appr-social-feed");
    expect(feed?.preview).toMatchObject({ kind: "social", contentId: "cnt-social-feed", channel: "instagram" });
    expect((await contentItem("cnt-social-feed"))?.approvalId).toBe("appr-social-feed");
    const creative = await getJson<{ url: string }>(`${BOARD}/content/cnt-social-feed/creative/0`);
    expect(creative.url.startsWith("data:image/svg+xml")).toBe(true);
  });

  it("lists a carousel with one picture for every slide", async () => {
    const { approvals } = await getJson<{ approvals: BoardApproval[] }>(`${BOARD}/approvals`);
    const carousel = approvals.find((row) => row.approvalId === "appr-social-carousel");
    expect(carousel?.preview).toMatchObject({ kind: "social", carousel: true, creativeCount: 5 });
    expect((await contentItem("cnt-social-carousel"))?.slides).toHaveLength(5);
    const last = await getJson<{ url: string }>(`${BOARD}/content/cnt-social-carousel/creative/4`);
    expect(decodeURIComponent(last.url)).toContain("How to get there");
  });

  it("schedules a post approved before its slot and lists it as an approved hold", async () => {
    const res = await post(`${BOARD}/approvals/appr-social-feed/approve`, { note: "" });
    const { approval } = (await res.json()) as { approval: BoardApproval };
    expect(approval.status).toBe("executed");
    expect(approval.result).toMatchObject({ scheduled: true, contentId: "cnt-social-feed" });
    const { holds } = await getJson<{ holds: BoardHold[] }>(`${BOARD}/holds`);
    const hold = holds.find((row) => row.holdId === approval.result?.holdId);
    expect(hold).toMatchObject({ approvedBy: "mock-owner", approvalId: "appr-social-feed", op: "content_publish" });
    expect(await contentItem("cnt-social-feed")).toMatchObject({ status: "scheduled", holdId: hold?.holdId });
    expect((await post(`${BOARD}/approvals/appr-social-feed/approve`)).status).toBe(409);
  });

  it("publishes at once when the slot has passed", async () => {
    const res = await post(`${BOARD}/approvals/appr-social-story/approve`);
    const { approval } = (await res.json()) as { approval: BoardApproval };
    expect(approval.result?.scheduled).toBeUndefined();
    expect(await contentItem("cnt-social-story")).toMatchObject({ status: "published" });
  });

  it("vetoes the item when the post is rejected and keeps the note", async () => {
    const res = await post(`${BOARD}/approvals/appr-social-feed/reject`, { note: "Name the real studio." });
    const { approval } = (await res.json()) as { approval: BoardApproval };
    expect(approval).toMatchObject({ status: "rejected", note: "Name the real studio." });
    expect(await contentItem("cnt-social-feed")).toMatchObject({
      status: "vetoed",
      lastError: "rejected: Name the real studio.",
    });
    const { holds } = await getJson<{ holds: BoardHold[] }>(`${BOARD}/holds`);
    expect(holds.some((row) => row.op === "content_publish")).toBe(false);
  });

  it("sends a failed item back to Approvals", async () => {
    expect(await contentItem("cnt-social-failed")).toMatchObject({ status: "failed" });
    const res = await post(`${BOARD}/content`, { contentId: "cnt-social-failed" });
    const { item } = (await res.json()) as { item: BoardContentItem };
    expect(item.status).toBe("creative");
    const { approvals } = await getJson<{ approvals: BoardApproval[] }>(`${BOARD}/approvals`);
    expect(approvals.find((row) => row.approvalId === item.approvalId)).toMatchObject({
      status: "pending",
      op: "content_publish",
    });
  });

  it("decides approvals from other tools without touching the calendar", async () => {
    const res = await post(`${BOARD}/approvals/appr-wa-reply/approve`);
    const { approval } = (await res.json()) as { approval: BoardApproval };
    expect(approval.status).toBe("executed");
    expect((await post(`${BOARD}/approvals/missing/approve`)).status).toBe(404);
  });
});
