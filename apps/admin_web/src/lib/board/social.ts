/** Calendar items and the owner-facing preview of a Facebook or Instagram post. */

export type BoardContentItem = {
  readonly contentId: string;
  readonly status?: string;
  readonly channel?: string;
  readonly pillar?: string;
  readonly slotAt?: string;
  readonly copyEn?: string;
  readonly copyZh?: string;
  readonly hashtags?: readonly string[];
  readonly template?: string;
  readonly holdId?: string;
  readonly platformPostId?: string;
  readonly deletedPostId?: string;
  readonly creativeKeys?: readonly string[];
  /** Two or more make an Instagram carousel; each slide has its own template and fields. */
  readonly slides?: readonly { readonly template?: string; readonly fields?: Readonly<Record<string, unknown>> }[];
  readonly performance?: Readonly<Record<string, unknown>>;
  /** The approval this item waits on, or the one that scheduled it. */
  readonly approvalId?: string;
  readonly approvedAt?: string;
  readonly lastError?: string;
};

/** Preview stored on a `content_publish` approval and on the hold an approval schedules. */
export type BoardSocialPreview = {
  readonly kind: "social";
  readonly contentId: string;
  readonly channel: string;
  readonly slotAt: string;
  readonly caption: string;
  readonly title: string;
  readonly pillar: string;
  readonly template: string;
  readonly linkPath: string;
  readonly creativeCount: number;
  /** True when every picture is posted, in order, as one Instagram carousel. */
  readonly carousel?: boolean;
  /** Fingerprint of what the card shows; the server refuses the decision when the item has changed since. */
  readonly digest?: string;
};

export type BoardCreativeResponse = {
  readonly url?: string;
  readonly dataUrl?: string;
  readonly error?: string;
};

/** Image src the admin page may paint. Presigned asset URLs are blocked by img-src. */
export function inlineCreativeSrc(body: BoardCreativeResponse | null | undefined): string | null {
  const inline = body?.dataUrl ?? "";
  if (inline.startsWith("data:image/")) return inline;
  const url = body?.url ?? "";
  if (url.startsWith("data:")) return url;
  return null;
}

export type CreativeView =
  | { readonly kind: "image"; readonly src: string; readonly openHref: string }
  | { readonly kind: "link"; readonly href: string }
  | { readonly kind: "error" }
  | { readonly kind: "pending" };

/** What Approvals and the content item show for one creative response. */
export function creativeView(body: BoardCreativeResponse | null | undefined): CreativeView {
  if (!body) return { kind: "pending" };
  if (body.error) return { kind: "error" };
  const src = inlineCreativeSrc(body);
  if (src) {
    const openHref = body.url?.startsWith("https://") ? body.url : src;
    return { kind: "image", src, openHref };
  }
  if (body.url?.startsWith("https://")) return { kind: "link", href: body.url };
  return { kind: "error" };
}

export function isSocialPreview(preview: unknown): preview is BoardSocialPreview {
  return !!preview && typeof preview === "object" && (preview as { kind?: unknown }).kind === "social";
}

const CHANNEL_LABELS: Readonly<Record<string, string>> = {
  facebook: "Facebook post",
  instagram: "Instagram post",
  instagram_story: "Instagram story",
};

export function socialChannelLabel(channel: string): string {
  return CHANNEL_LABELS[channel] ?? channel;
}

/** True when approving would publish at once because the slot is no longer ahead. */
export function socialSlotPassed(slotAt: string, nowMs: number): boolean {
  const when = Date.parse(slotAt);
  return Number.isNaN(when) || when <= nowMs;
}

/** True when a board-published item is not in Approvals and can be sent there again. */
export function canRequestApproval(item: BoardContentItem): boolean {
  if ((item.channel ?? "").startsWith("assisted")) return false;
  if (item.status === "failed" || item.status === "drafted") return true;
  return item.status === "creative" && !item.approvalId;
}

/** Status shown for a calendar item; a rendered item with an approval is waiting on the owner. */
export function contentStatusLabel(item: BoardContentItem): string {
  if (item.status === "creative" && item.approvalId) return "awaiting approval";
  if (item.status === "scheduled" && item.approvedAt) return "approved, scheduled";
  return item.status ?? "";
}
