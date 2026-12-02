import type { BoardApproval, BoardContentItem, BoardSocialPreview } from "../boardModel";

const HOUR_MS = 3_600_000;
const NOW = Date.now();
const CREATED_AT = new Date(NOW - 2 * HOUR_MS).toISOString();
const HASHTAGS = ["stanley", "赤柱", "siutindei"];

function seed(contentId: string, channel: string, slotAt: string, pillar: string, copyEn: string, copyZh: string): BoardContentItem {
  return {
    contentId,
    status: "creative",
    channel,
    pillar,
    slotAt,
    copyEn,
    copyZh,
    hashtags: HASHTAGS,
    template: "spotlight",
    creativeKeys: channel === "instagram_story" ? ["0.png"] : ["0.png", "1.png"],
  };
}

const SEEDS: readonly BoardContentItem[] = [
  seed(
    "cnt-social-feed",
    "instagram",
    new Date(NOW + 20 * HOUR_MS).toISOString(),
    "neighbourhood",
    "Four things to do with a five-year-old in Stanley this Saturday, all within a ten-minute walk of the plaza.",
    "星期六帶五歲小朋友去赤柱：四個活動，全部由廣場步行十分鐘內。",
  ),
  seed(
    "cnt-social-story",
    "instagram_story",
    new Date(NOW - HOUR_MS).toISOString(),
    "activity spotlight",
    "Sailing taster for ages 7 to 12 at Stanley Main Beach.",
    "赤柱正灘帆船體驗，適合七至十二歲。",
  ),
];

function captionOf(item: BoardContentItem): string {
  if (item.channel === "instagram_story") return "";
  const tags = (item.hashtags ?? []).map((tag) => `#${tag}`).join(" ");
  return [item.copyEn, item.copyZh, tags].filter(Boolean).join("\n\n");
}

function previewOf(item: BoardContentItem): BoardSocialPreview {
  return {
    kind: "social",
    contentId: item.contentId,
    channel: item.channel ?? "",
    slotAt: item.slotAt ?? "",
    caption: captionOf(item),
    title: item.copyEn ?? "",
    pillar: item.pillar ?? "",
    template: item.template ?? "spotlight",
    linkPath: "/en/activities",
    creativeCount: item.creativeKeys?.length ?? 1,
  };
}

/** The approval the server opens for a calendar item, as board_publish_gate.request_publish does. */
export function socialApproval(item: BoardContentItem, approvalId: string, createdAt: string): BoardApproval {
  return {
    approvalId,
    status: "pending",
    personaId: "cmo",
    displayName: "Maya",
    toolId: "content",
    toolLabel: "Content",
    op: "content_publish",
    kind: "write",
    arguments: { contentId: item.contentId, slotAt: item.slotAt ?? "", channel: item.channel ?? "", reason: "calendar slot" },
    summary: "Publish a calendar item",
    reason: "calendar slot",
    context: { kind: "task" },
    createdAt,
    updatedAt: createdAt,
    preview: previewOf(item),
  };
}

function approvalIdOf(item: BoardContentItem): string {
  return item.contentId.replace(/^cnt-/, "appr-");
}

/** Two posts waiting for the owner: one ahead of its slot, one whose slot has passed. */
export const socialApprovalsFixture: BoardApproval[] = SEEDS.map((item) => socialApproval(item, approvalIdOf(item), CREATED_AT));

export const socialContentFixture: BoardContentItem[] = [
  ...SEEDS.map((item) => ({ ...item, approvalId: approvalIdOf(item) })),
  {
    ...seed(
      "cnt-social-failed",
      "facebook",
      new Date(NOW + 44 * HOUR_MS).toISOString(),
      "offer",
      "Two free trial classes in Stanley this week.",
      "本週赤柱兩個免費試堂。",
    ),
    status: "failed",
    lastError: "changed after the founder approved it; approve it again",
  },
];

function escapeXml(text: string): string {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;");
}

/** A stand-in picture so the approval card shows something without the assets bucket. */
export function mockCreativeUrl(item: BoardContentItem | undefined, index: number): string {
  const height = item?.channel === "instagram_story" ? 1920 : 1080;
  const text = (index === 1 ? item?.copyZh : item?.copyEn) || item?.copyZh || "Siu Tin Dei";
  const label = text.length > 34 ? `${text.slice(0, 33)}…` : text;
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 ${height}">` +
    `<rect width="1080" height="${height}" fill="#fffaec"/>` +
    `<rect x="60" y="60" width="960" height="${height - 120}" rx="48" fill="#f5c51b"/>` +
    `<text x="540" y="${height / 2}" text-anchor="middle" font-family="sans-serif" font-size="52" font-weight="700" fill="#2e1d12">${escapeXml(label)}</text>` +
    `<text x="540" y="${height - 130}" text-anchor="middle" font-family="sans-serif" font-size="36" fill="#6b4e0e">mock creative</text>` +
    `</svg>`;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}
