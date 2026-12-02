import type { BoardBoundaries } from "./types";

export type BoardContentSettings = NonNullable<BoardBoundaries["content"]>;

/** The admin Lambda keeps a count inside 0 to this, and this many pillars. */
export const CONTENT_PLAN_MAX_PER_WEEK = 50;
export const CONTENT_PLAN_MAX_PILLARS = 20;
/** The weekly brief quotes this much of the voice. */
export const CONTENT_PLAN_VOICE_MAX = 600;

/** Story counts use the channel id. The wire contract leaves `perWeek` keys unchanged. */
export const CONTENT_PLAN_CHANNELS = [
  { key: "facebook", label: "Facebook posts" },
  { key: "instagram", label: "Instagram posts" },
  { key: "instagram_story", label: "Instagram stories" },
  { key: "seo", label: "SEO articles" },
] as const;

export type ContentPlanChannel = (typeof CONTENT_PLAN_CHANNELS)[number]["key"];

export type BoardContentPlan = {
  readonly perWeek: Readonly<Record<ContentPlanChannel, number>>;
  readonly pillars: readonly string[];
  readonly voice: string;
};

export type BoardContentPlanPatch = {
  readonly boundaries: { readonly content: BoardContentSettings & { readonly perWeek: Readonly<Record<string, unknown>> } };
};

function isRecord(value: unknown): value is Readonly<Record<string, unknown>> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function count(value: unknown): number {
  const n = Math.trunc(Number(value));
  return Number.isFinite(n) ? Math.min(CONTENT_PLAN_MAX_PER_WEEK, Math.max(0, n)) : 0;
}

/** The plan in the settings, or `null` when a channel count is missing. */
export function readContentPlan(content: BoardContentSettings | undefined): BoardContentPlan | null {
  const perWeek = content?.perWeek;
  if (!content || !isRecord(perWeek)) return null;
  if (CONTENT_PLAN_CHANNELS.some(({ key }) => typeof perWeek[key] !== "number")) return null;
  return {
    perWeek: {
      facebook: count(perWeek.facebook),
      instagram: count(perWeek.instagram),
      instagram_story: count(perWeek.instagram_story),
      seo: count(perWeek.seo),
    },
    pillars: Array.isArray(content.pillars) ? content.pillars.filter((x): x is string => typeof x === "string") : [],
    voice: typeof content.voice === "string" ? content.voice : "",
  };
}

/** Whole counts inside the limits, pillars trimmed and unique, voice trimmed. */
export function cleanContentPlan(plan: BoardContentPlan): BoardContentPlan {
  const seen = new Set<string>();
  const pillars: string[] = [];
  for (const raw of plan.pillars) {
    const pillar = raw.trim();
    if (!pillar || seen.has(pillar.toLowerCase())) continue;
    seen.add(pillar.toLowerCase());
    pillars.push(pillar);
  }
  return {
    perWeek: {
      facebook: count(plan.perWeek.facebook),
      instagram: count(plan.perWeek.instagram),
      instagram_story: count(plan.perWeek.instagram_story),
      seo: count(plan.perWeek.seo),
    },
    pillars: pillars.slice(0, CONTENT_PLAN_MAX_PILLARS),
    voice: plan.voice.trim(),
  };
}

/**
 * The body for `PUT /settings`. The Lambda replaces `boundaries.content` as a
 * whole, so the keys this form does not edit go back as they were.
 */
export function contentPlanPatch(content: BoardContentSettings, plan: BoardContentPlan): BoardContentPlanPatch {
  const cleaned = cleanContentPlan(plan);
  const perWeek = { ...(isRecord(content.perWeek) ? content.perWeek : {}), ...cleaned.perWeek };
  return { boundaries: { content: { ...content, pillars: cleaned.pillars, voice: cleaned.voice, perWeek } } };
}

export function contentPlanSocialTotal(plan: BoardContentPlan): number {
  return plan.perWeek.facebook + plan.perWeek.instagram + plan.perWeek.instagram_story;
}
