import { describe, expect, it } from "vitest";
import { defaultStatementBookTab, rowParamForStatementTab } from "./statementBookTabs";

describe("defaultStatementBookTab", () => {
  it("opens Executive Board on Siu Tin Dei when no tab is requested", () => {
    expect(defaultStatementBookTab(true, "")).toBe("board");
    expect(defaultStatementBookTab(true, "?section=tasks&task=abc")).toBe("board");
    expect(defaultStatementBookTab(true, "?tab=board")).toBe("board");
  });

  it("honours an explicit book tab on Siu Tin Dei", () => {
    expect(defaultStatementBookTab(true, "?tab=dashboard")).toBe("dashboard");
    expect(defaultStatementBookTab(true, "?tab=expenses")).toBe("expenses");
    expect(defaultStatementBookTab(true, "?tab=gains")).toBe("gains");
  });

  it("keeps Dashboard as the default on books without an Executive Board", () => {
    expect(defaultStatementBookTab(false, "")).toBe("dashboard");
    expect(defaultStatementBookTab(false, "?tab=expenses")).toBe("expenses");
    expect(defaultStatementBookTab(false, "?tab=board")).toBe("dashboard");
    expect(defaultStatementBookTab(false, "?tab=linkedin")).toBe("dashboard");
  });

  it("opens LinkedIn on LX Software when that tab is requested", () => {
    expect(defaultStatementBookTab(false, "?tab=linkedin", { linkedIn: true })).toBe("linkedin");
    expect(defaultStatementBookTab(false, "", { linkedIn: true })).toBe("dashboard");
  });

  it("keeps the posted-row parameter while LinkedIn Posted is open", () => {
    expect(rowParamForStatementTab("linkedin", "lx-software", "?tab=linkedin&section=published")).toBe(
      "linkedin-posted",
    );
    expect(rowParamForStatementTab("linkedin", "lx-software", "?tab=linkedin&section=ideas")).toBe("linkedin-idea");
    expect(rowParamForStatementTab("linkedin", "lx-software", "?tab=linkedin&section=drafts")).toBe("linkedin-post");
    expect(rowParamForStatementTab("linkedin", "lx-software", "?tab=linkedin&section=calendar")).toBeNull();
  });

  it("opens Resume on LX Software when that tab is requested", () => {
    expect(defaultStatementBookTab(false, "?tab=resume", { resume: true })).toBe("resume");
    expect(defaultStatementBookTab(false, "?tab=resume")).toBe("dashboard");
    expect(defaultStatementBookTab(false, "?tab=resume", { linkedIn: true })).toBe("dashboard");
  });
});
