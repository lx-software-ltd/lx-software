import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminFetchJson } from "../lib/apiAdminClient";
import { BOARD_API_BASE, DEFAULT_BOARD_BOUNDARIES, type BoardOverview, type BoardSettings } from "../lib/boardModel";
import { BOARD_QUERY_KEY } from "./useBoard";
import { contentPlanSaveMutationOptions } from "./useBoardContentPlan";

vi.mock("../lib/apiAdminClient", async () => {
  const actual = await vi.importActual<typeof import("../lib/apiAdminClient")>("../lib/apiAdminClient");
  return { ...actual, adminFetchJson: vi.fn() };
});

const fetchMock = vi.mocked(adminFetchJson);

const CONTENT = {
  pillars: ["activity spotlight"],
  voice: "Helpful neighbour.",
  languages: ["en", "zh-HK"],
  perWeek: { facebook: 7, instagram: 7, instagram_story: 7, seo: 2 },
  windowsHkt: [10, 20],
};

const PLAN = {
  perWeek: { facebook: 4, instagram: 4, instagram_story: 5, seo: 2 },
  pillars: ["thursday list"],
  voice: "A Stanley parent writing to neighbours.",
};

describe("content plan save mutation", () => {
  let qc: QueryClient;

  beforeEach(() => {
    fetchMock.mockReset();
    qc = new QueryClient();
  });

  it("puts only the content settings, so holds and reply policy are not sent", async () => {
    fetchMock.mockResolvedValueOnce({ settings: {} });
    await contentPlanSaveMutationOptions(qc).mutationFn({ content: CONTENT, plan: PLAN });
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe(`${BOARD_API_BASE}/settings`);
    expect(init?.method).toBe("PUT");
    expect(JSON.parse(String(init?.body))).toEqual({
      boundaries: { content: { ...CONTENT, ...PLAN } },
    });
  });

  it("puts the saved settings in the overview and refetches the board", () => {
    const saved = { boundaries: { ...DEFAULT_BOARD_BOUNDARIES, content: { ...CONTENT, ...PLAN } } } as BoardSettings;
    qc.setQueryData(BOARD_QUERY_KEY, { settings: {} } as BoardOverview);
    const spy = vi.spyOn(qc, "invalidateQueries");
    contentPlanSaveMutationOptions(qc).onSuccess(saved);
    expect(qc.getQueryData<BoardOverview>(BOARD_QUERY_KEY)?.settings).toEqual(saved);
    expect(spy).toHaveBeenCalledWith({ queryKey: BOARD_QUERY_KEY });
  });
});
