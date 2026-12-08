import type { BoardContentSettings } from "../boardModel";

/** The Lambda's default content settings, as the SPA reads them off the wire. */
export const contentSettingsFixture: BoardContentSettings = {
  pillars: ["activity spotlight", "district guide", "seasonal guide", "parenting tip", "provider story", "product news"],
  voice: "Helpful neighbour, not a brand. Specific places, dates and prices. No superlatives.",
  languages: ["en", "zh-HK"],
  perWeek: { facebook: 7, instagram: 7, instagram_story: 7, seo: 2 },
  windowsHkt: [10, 20],
  assistedChannels: ["assisted_xiaohongshu", "assisted_fb_group", "assisted_whatsapp_channel"],
};
