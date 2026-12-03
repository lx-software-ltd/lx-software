import { describe, expect, it } from "vitest";
import { ADMIN_NAV_GROUPS } from "./adminNav";

describe("adminNav", () => {
  it("lists Evolve Sprouts before Siu Tin Dei in the product group", () => {
    const labels = ADMIN_NAV_GROUPS[1].map((item) => item.label);
    expect(labels).toEqual([
      "House Finance",
      "LX Software",
      "Evolve Sprouts",
      "Siu Tin Dei",
      "Finding Alpha",
    ]);
  });
});
