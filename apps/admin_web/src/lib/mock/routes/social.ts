import { isSocialPreview, type BoardApproval, type BoardHold } from "../../boardModel";
import { mockCreativeUrl, socialApproval } from "../socialApprovals";
import type { MockCtx } from "./types";
import { json, parseBody, state } from "./context";

const BOARD = "/v1/admin/siutindei/board";
const APPROVALS_PREFIX = `${BOARD}/approvals/`;
const CONTENT_PREFIX = `${BOARD}/content/`;
const SLOT_GRACE_MS = 2 * 60 * 1000;

function patchContent(contentId: string, changes: Record<string, unknown>): void {
  const idx = state.content.findIndex((row) => row.contentId === contentId);
  if (idx >= 0) state.content[idx] = { ...state.content[idx], ...changes };
}

/** Mirrors board_publish_gate: before the slot the post is scheduled, after it the post goes out. */
function approveSocial(approval: BoardApproval, now: Date): Record<string, unknown> {
  const contentId = String(approval.arguments.contentId ?? "");
  const slotAt = String(approval.arguments.slotAt ?? "");
  const approvedAt = now.toISOString();
  if (Date.parse(slotAt) > now.getTime() + SLOT_GRACE_MS) {
    const holdId = `hold-${approval.approvalId}`;
    const channel = String(approval.arguments.channel ?? "");
    const hold: BoardHold = {
      holdId,
      status: "scheduled",
      actionClass: "publish",
      classKey: `publish:${channel}`,
      personaId: approval.personaId,
      displayName: approval.displayName,
      op: approval.op,
      toolId: approval.toolId,
      arguments: approval.arguments,
      summary: `Publish the approved ${channel} post`,
      createdAt: approvedAt,
      executeAt: slotAt,
      preview: approval.preview,
      approvedBy: "mock-owner",
      approvalId: approval.approvalId,
    };
    state.holds = [...state.holds, hold];
    patchContent(contentId, { status: "scheduled", holdId, approvedAt, lastError: "" });
    return { ok: true, scheduled: true, contentId, holdId, executeAt: slotAt };
  }
  const platformPostId = `mock-post-${contentId}`;
  patchContent(contentId, { status: "published", platformPostId, approvedAt, lastError: "" });
  return { ok: true, contentId, platformPostId };
}

/** Owner decision on an approval; the mock has no other writer for these. */
export function handleApprovalDecision(ctx: MockCtx): Response | null {
  if (!(ctx.method === "POST" && ctx.path.startsWith(APPROVALS_PREFIX))) return null;
  const match = /^(.+)\/(approve|reject)$/.exec(ctx.path.slice(APPROVALS_PREFIX.length));
  if (!match) return null;
  const approvalId = decodeURIComponent(match[1]);
  const idx = state.approvals.findIndex((row) => row.approvalId === approvalId);
  if (idx < 0) return json({ message: "Approval not found" }, 404);
  const current = state.approvals[idx];
  if (current.status !== "pending") return json({ message: "This approval was already decided" }, 409);
  const body = parseBody(ctx.init);
  const now = new Date();
  const note = typeof body.note === "string" ? body.note : "";
  const decided = { decidedAt: now.toISOString(), updatedAt: now.toISOString(), note };
  if (match[2] === "reject") {
    state.approvals[idx] = { ...current, ...decided, status: "rejected" };
    if (isSocialPreview(current.preview)) {
      patchContent(current.preview.contentId, { status: "vetoed", lastError: note ? `rejected: ${note}` : "rejected" });
    }
    return json({ approval: state.approvals[idx] });
  }
  const args = body.arguments && typeof body.arguments === "object" ? (body.arguments as Record<string, unknown>) : null;
  const approved: BoardApproval = args ? { ...current, arguments: { ...current.arguments, ...args } } : current;
  const result = isSocialPreview(approved.preview) ? approveSocial(approved, now) : { ok: true };
  state.approvals[idx] = { ...approved, ...decided, status: "executed", result };
  return json({ approval: state.approvals[idx] });
}

/** POST content with the id of an existing item sends it to Approvals again. */
export function handleContentRequestApproval(ctx: MockCtx): Response | null {
  if (!(ctx.method === "POST" && ctx.path === `${BOARD}/content`)) return null;
  const contentId = String(parseBody(ctx.init).contentId ?? "");
  const item = state.content.find((row) => row.contentId === contentId);
  if (!item) return null;
  const now = new Date().toISOString();
  const approval = socialApproval(item, `appr-${contentId}-${state.approvals.length + 1}`, now);
  state.approvals = [approval, ...state.approvals];
  patchContent(contentId, { status: "creative", approvalId: approval.approvalId, lastError: "" });
  return json({ item: state.content.find((row) => row.contentId === contentId) });
}

export function handleContentCreative(ctx: MockCtx): Response | null {
  if (!(ctx.path.startsWith(CONTENT_PREFIX) && ctx.path.includes("/creative/"))) return null;
  const [rawId, , rawIndex] = ctx.path.slice(CONTENT_PREFIX.length).split("/");
  const item = state.content.find((row) => row.contentId === decodeURIComponent(rawId));
  return json({ url: mockCreativeUrl(item, Number(rawIndex) || 0), key: `${rawIndex || 0}.png` });
}
