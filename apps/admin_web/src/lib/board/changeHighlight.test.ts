import { describe, expect, it } from "vitest";
import { highlightChangeText } from "./changeHighlight";

function marked(side: readonly { text: string; kind: string }[], kind: string): string[] {
  return side.filter((segment) => segment.kind === kind).map((segment) => segment.text);
}

describe("highlightChangeText", () => {
  it("marks only the changed middle, the way the audit marks a changed string", () => {
    const { before, after } = highlightChangeText("Saturday class $280", "Saturday class $320");
    expect(before.map((segment) => segment.text).join("")).toBe("Saturday class $280");
    expect(after.map((segment) => segment.text).join("")).toBe("Saturday class $320");
    expect(marked(before, "removed")).toEqual(["$280"]);
    expect(marked(after, "added")).toEqual(["$320"]);
    expect(marked(before, "same")).toEqual(["Saturday class "]);
    expect(marked(after, "same")).toEqual(["Saturday class "]);
  });

  it("leaves an unchanged digest unmarked", () => {
    const { before, after } = highlightChangeText("Same page", "Same page");
    expect(marked(before, "removed")).toEqual([]);
    expect(marked(after, "added")).toEqual([]);
  });

  it("marks a whole side when the other side is empty", () => {
    const added = highlightChangeText("", "New class $100");
    expect(added.before).toEqual([]);
    expect(marked(added.after, "added")).toEqual(["New class $100"]);
    const removed = highlightChangeText("Old class $100", "");
    expect(removed.after).toEqual([]);
    expect(marked(removed.before, "removed")).toEqual(["Old class $100"]);
  });

  it("marks both whole sides when the change is only an insertion, as the audit does", () => {
    const { before, after } = highlightChangeText("Saturday class", "Saturday class $320");
    expect(marked(before, "removed")).toEqual(["Saturday class"]);
    expect(marked(after, "added")).toEqual(["Saturday class $320"]);
  });
});
