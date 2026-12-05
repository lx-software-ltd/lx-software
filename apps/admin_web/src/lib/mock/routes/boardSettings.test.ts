import { beforeEach, describe, expect, it } from "vitest";
import type { BoardSettings } from "../../boardModel";
import { mockAdminFetch, resetAdminMockState } from "../mockAdminApi";
import { captureBoardSettings, restoreBoardSettings, state } from "./context";

const BOARD = "/v1/admin/siutindei/board";
const NEW_COUNTS = { facebook: 4, instagram: 4, instagram_story: 5, seo: 2 };

async function boundaries(): Promise<NonNullable<BoardSettings["boundaries"]>> {
  const body = (await (await mockAdminFetch(BOARD)).json()) as { settings: BoardSettings };
  if (!body.settings.boundaries) throw new Error("the overview has no boundaries");
  return body.settings.boundaries;
}

async function put(path: string, body: unknown): Promise<Response> {
  return mockAdminFetch(`${BOARD}${path}`, { method: "PUT", body: JSON.stringify(body) });
}

describe("mock board settings", () => {
  beforeEach(() => {
    resetAdminMockState();
  });

  it("starts with the content plan the Lambda defaults to", async () => {
    const { content } = await boundaries();
    expect(content?.perWeek).toEqual({ facebook: 7, instagram: 7, instagram_story: 7, seo: 2 });
    expect(content?.pillars).toHaveLength(6);
  });

  it("saves the content plan and answers with every boundary", async () => {
    const before = await boundaries();
    const res = await put("/settings", { boundaries: { content: { ...before.content, perWeek: NEW_COUNTS } } });
    const saved = ((await res.json()) as { settings: BoardSettings }).settings.boundaries;
    expect(saved?.content?.perWeek).toEqual(NEW_COUNTS);
    expect(saved?.holds).toEqual(before.holds);
    expect(saved?.reply).toEqual(before.reply);
    expect((await boundaries()).content?.perWeek).toEqual(NEW_COUNTS);
  });

  it("keeps the content plan when the Boundaries card saves an older copy of it", async () => {
    const stale = await boundaries();
    await put("/settings", { boundaries: { content: { ...stale.content, perWeek: NEW_COUNTS } } });
    await put("/boundaries", { ...stale, holds: { ...stale.holds, publish: 12 }, version: 1 });
    const after = await boundaries();
    expect(after.holds.publish).toBe(12);
    expect(after.content?.perWeek).toEqual(NEW_COUNTS);
  });

  it("restores the describe switch and the ignore list from a snapshot", () => {
    state.settings = {
      ...state.settings,
      catalog: { ...(state.settings.catalog ?? {}), enrichEnabled: false },
    };
    state.boundaries = {
      ...state.boundaries,
      inboundIgnore: [{ id: "console", handles: ["sample.family"], names: ["Kidzone"] }],
    };
    const bag = new Map<string, string>();
    const storage = {
      getItem: (key: string) => bag.get(key) ?? null,
      setItem: (key: string, value: string) => {
        bag.set(key, value);
      },
      removeItem: (key: string) => {
        bag.delete(key);
      },
    };
    captureBoardSettings(storage);
    resetAdminMockState();
    expect(state.settings.catalog?.enrichEnabled).not.toBe(false);
    restoreBoardSettings(storage);
    expect(state.settings.catalog?.enrichEnabled).toBe(false);
    expect(state.boundaries.inboundIgnore?.[0]?.handles).toEqual(["sample.family"]);
    expect(state.boundaries.inboundIgnore?.[0]?.names).toEqual(["Kidzone"]);
  });
});
