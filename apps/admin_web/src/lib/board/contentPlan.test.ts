import { describe, expect, it } from "vitest";
import { wireFormat } from "../contracts/generated";
import { fromWire, toWire, type WireContract } from "../wireFormat";
import {
  CONTENT_PLAN_MAX_PILLARS,
  cleanContentPlan,
  contentPlanPatch,
  contentPlanSocialTotal,
  readContentPlan,
  type BoardContentPlan,
} from "./contentPlan";

const CONTENT = {
  pillars: ["activity spotlight", "district guide"],
  voice: "Helpful neighbour, not a brand.",
  languages: ["en", "zh-HK"],
  perWeek: { facebook: 7, instagram: 7, instagram_story: 7, seo: 2 },
  windowsHkt: [10, 20],
  assistedChannels: ["assisted_xiaohongshu", "assisted_fb_group"],
};

const PLAN: BoardContentPlan = {
  perWeek: { facebook: 4, instagram: 4, instagram_story: 5, seo: 2 },
  pillars: ["thursday list", "founder note"],
  voice: "A Stanley parent writing to neighbours.",
};

describe("readContentPlan", () => {
  it("reads the counts, the pillars and the voice", () => {
    expect(readContentPlan(CONTENT)).toEqual({
      perWeek: { facebook: 7, instagram: 7, instagram_story: 7, seo: 2 },
      pillars: ["activity spotlight", "district guide"],
      voice: "Helpful neighbour, not a brand.",
    });
  });

  it("has no plan when the settings carry no counts", () => {
    expect(readContentPlan(undefined)).toBeNull();
    expect(readContentPlan({ voice: "x" })).toBeNull();
    expect(readContentPlan({ perWeek: { facebook: 7, instagram: 7, seo: 2 } })).toBeNull();
  });
});

describe("cleanContentPlan", () => {
  it("keeps counts whole and inside 0 to 50", () => {
    const cleaned = cleanContentPlan({
      ...PLAN,
      perWeek: { facebook: -3, instagram: 4.7, instagram_story: 99, seo: Number.NaN },
    });
    expect(cleaned.perWeek).toEqual({ facebook: 0, instagram: 4, instagram_story: 50, seo: 0 });
  });

  it("trims pillars, drops blanks and repeats, and keeps the first twenty", () => {
    const many = Array.from({ length: 30 }, (_, n) => `pillar ${n}`);
    const cleaned = cleanContentPlan({ ...PLAN, pillars: ["  Thursday list ", "", "thursday LIST", ...many] });
    expect(cleaned.pillars.slice(0, 2)).toEqual(["Thursday list", "pillar 0"]);
    expect(cleaned.pillars).toHaveLength(CONTENT_PLAN_MAX_PILLARS);
  });

  it("trims the voice", () => {
    expect(cleanContentPlan({ ...PLAN, voice: "  Name the street.\n" }).voice).toBe("Name the street.");
  });
});

describe("contentPlanPatch", () => {
  it("sends only the content settings, with the keys the form does not edit", () => {
    expect(contentPlanPatch(CONTENT, PLAN)).toEqual({
      boundaries: {
        content: {
          pillars: ["thursday list", "founder note"],
          voice: "A Stanley parent writing to neighbours.",
          languages: ["en", "zh-HK"],
          perWeek: { facebook: 4, instagram: 4, instagram_story: 5, seo: 2 },
          windowsHkt: [10, 20],
          assistedChannels: ["assisted_xiaohongshu", "assisted_fb_group"],
        },
      },
    });
  });

  it("keeps a count for a channel the form does not show", () => {
    const patch = contentPlanPatch({ ...CONTENT, perWeek: { ...CONTENT.perWeek, newsletter: 1 } }, PLAN);
    expect(patch.boundaries.content.perWeek).toEqual({
      facebook: 4,
      instagram: 4,
      instagram_story: 5,
      seo: 2,
      newsletter: 1,
    });
  });
});

describe("contentPlanSocialTotal", () => {
  it("counts Facebook, Instagram and stories, not articles", () => {
    expect(contentPlanSocialTotal(PLAN)).toBe(13);
  });
});

describe("the story count on the wire", () => {
  const contract = wireFormat as unknown as WireContract;

  it("keeps the instagram_story channel id on the way in and out", () => {
    const fromLambda = { boundaries: { content: { per_week: { facebook: 7, instagram: 7, instagram_story: 7, seo: 2 } } } };
    const decoded = fromWire(fromLambda, contract) as { boundaries: { content: Record<string, unknown> } };
    expect(readContentPlan(decoded.boundaries.content)?.perWeek.instagram_story).toBe(7);
    expect(toWire(contentPlanPatch(decoded.boundaries.content, PLAN), contract)).toMatchObject({
      boundaries: { content: { per_week: { facebook: 4, instagram: 4, instagram_story: 5, seo: 2 } } },
    });
  });
});
