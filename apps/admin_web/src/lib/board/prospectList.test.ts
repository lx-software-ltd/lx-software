import { describe, expect, it } from "vitest";
import { matchesProspectDistrict, matchesProspectStage } from "./prospectList";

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

describe("matchesProspectDistrict", () => {
  it("matches a partial district name without regard to case", () => {
    expect(matchesProspectDistrict("Southern", "Sou")).toBe(true);
    expect(matchesProspectDistrict("Southern", "sou")).toBe(true);
    expect(matchesProspectDistrict("Southern", "  Sou  ")).toBe(true);
    expect(matchesProspectDistrict("Sha Tin", "sha")).toBe(true);
  });

  it("leaves the list unfiltered when the box is empty", () => {
    expect(matchesProspectDistrict("Southern", "")).toBe(true);
    expect(matchesProspectDistrict("Southern", "   ")).toBe(true);
    expect(matchesProspectDistrict(undefined, "")).toBe(true);
  });

  it("does not match a different district", () => {
    expect(matchesProspectDistrict("Sha Tin", "Sou")).toBe(false);
    expect(matchesProspectDistrict(undefined, "Sou")).toBe(false);
  });

  it("matches a neighbourhood typed in the district box", () => {
    expect(matchesProspectDistrict("Southern", "Stanley", "Stanley")).toBe(true);
    expect(matchesProspectDistrict("Southern", "stan", "Stanley")).toBe(true);
    expect(matchesProspectDistrict("Sha Tin", "Stanley")).toBe(false);
  });
});
