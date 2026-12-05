import { describe, expect, it } from "vitest";
import type { BoardSettings } from "./types";
import { inboundIgnoreDraft, inboundIgnoreText } from "./members";

const base = { boundaries: { inboundIgnore: [] } } as unknown as BoardSettings;

describe("inboundIgnoreDraft", () => {
  it("treats a dotted @ line as a handle and a bare word as a name", () => {
    const rows = inboundIgnoreDraft("@sample.family\nKidzone\ndesk@example.com", base);
    expect(rows?.[0]).toMatchObject({
      id: "console",
      handles: ["sample.family"],
      names: ["Kidzone"],
      emails: ["desk@example.com"],
    });
    expect(inboundIgnoreText({ ...base, boundaries: { ...base.boundaries, inboundIgnore: rows } })).toBe(
      "@sample.family\nKidzone\ndesk@example.com",
    );
  });

  it("keeps phones and sender ids, and other entries that store them", () => {
    const current = {
      boundaries: {
        inboundIgnore: [
          { id: "console", handles: ["old"], phones: ["+85200000000"], senderIds: ["ig-1"] },
          { id: "other", names: ["Other Page"], phones: ["+85200000001"] },
        ],
      },
    } as unknown as BoardSettings;
    const rows = inboundIgnoreDraft("@sample.family", current);
    expect(rows).toEqual([
      {
        id: "console",
        handles: ["sample.family"],
        names: [],
        emails: [],
        phones: ["+85200000000"],
        senderIds: ["ig-1"],
        note: "Added in Settings",
      },
      {
        id: "other",
        handles: [],
        names: [],
        emails: [],
        phones: ["+85200000001"],
      },
    ]);
  });
});
