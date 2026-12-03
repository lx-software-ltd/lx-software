import { describe, expect, it } from "vitest";
import { matchesProspectStage } from "./prospectList";

describe("matchesProspectStage", () => {
  it("omits suppressed rows from All", () => {
    expect(matchesProspectStage("suppressed", "")).toBe(false);
    expect(matchesProspectStage("qualified", "")).toBe(true);
    expect(matchesProspectStage(undefined, "")).toBe(true);
  });

  it("shows suppressed rows when that stage is selected", () => {
    expect(matchesProspectStage("suppressed", "suppressed")).toBe(true);
    expect(matchesProspectStage("qualified", "suppressed")).toBe(false);
  });
});
