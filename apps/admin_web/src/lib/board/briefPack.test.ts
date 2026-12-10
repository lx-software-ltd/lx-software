import { describe, expect, it } from "vitest";
import { BOARD_BRIEF_PACK_CHARS, briefPackWarning } from "./briefPack";

describe("briefPackWarning", () => {
  it("stays quiet when the pack can render the whole brief", () => {
    expect(briefPackWarning("a".repeat(BOARD_BRIEF_PACK_CHARS))).toBeNull();
  });

  it("names how much the board will not see", () => {
    expect(briefPackWarning("a".repeat(BOARD_BRIEF_PACK_CHARS + 4))).toBe(
      "The board reads the first 12,000 characters. 4 characters at the end are left out.",
    );
  });
});
