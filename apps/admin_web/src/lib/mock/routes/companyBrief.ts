import { boardOverviewFixture } from "../fixtures";
import { briefPackWarning } from "../../board/briefPack";
import type { MockCtx } from "./types";
import { json, parseBody, state } from "./context";

const BOARD = "/v1/admin/siutindei/board";
const STORED = "lx-mock-company-brief";

type SavedBrief = {
  markdown: string;
  updatedAt: string;
  renderedChars: number;
  omittedChars: number;
  warning?: string;
};

function storage(): Storage | null {
  if (import.meta.env.MODE === "test") return null;
  if (typeof sessionStorage === "undefined") return null;
  return sessionStorage;
}

function readStored(): SavedBrief | null {
  const store = storage();
  const text = store?.getItem(STORED);
  if (!text) return null;
  try {
    const parsed = JSON.parse(text) as SavedBrief;
    if (!parsed || typeof parsed.markdown !== "string") return null;
    return parsed;
  } catch {
    store?.removeItem(STORED);
    return null;
  }
}

let saved: SavedBrief | null = readStored();

/** Saves the company brief and serves it back on the overview, including after a reload. */
export function handleCompanyBrief(ctx: MockCtx): Response | null {
  if (ctx.method === "GET" && ctx.path === BOARD) {
    if (!saved) return null;
    return json({
      ...boardOverviewFixture,
      brief: saved,
      settings: { ...state.settings, boundaries: state.boundaries },
    });
  }
  if (!(ctx.method === "PUT" && ctx.path === `${BOARD}/brief`)) return null;
  const body = parseBody(ctx.init);
  const markdown = typeof body.markdown === "string" ? body.markdown : "";
  const warning = briefPackWarning(markdown);
  const brief: SavedBrief = {
    markdown,
    updatedAt: new Date().toISOString(),
    renderedChars: Math.min(markdown.length, 12000),
    omittedChars: Math.max(0, markdown.length - 12000),
    ...(warning ? { warning } : {}),
  };
  saved = brief;
  storage()?.setItem(STORED, JSON.stringify(brief));
  return json({ brief });
}
