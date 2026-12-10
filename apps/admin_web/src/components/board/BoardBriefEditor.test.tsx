import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BOARD_BRIEF_PACK_CHARS } from "../../lib/board/briefPack";
import { BoardBriefEditor } from "./BoardBriefEditor";

describe("BoardBriefEditor", () => {
  it("warns while typing past the pack limit and still saves the full text", () => {
    const onSave = vi.fn();
    render(
      <BoardBriefEditor brief={{ markdown: "Short brief." }} isSaving={false} onSave={onSave} />,
    );
    expect(screen.queryByRole("status")).toBeNull();
    const box = screen.getByLabelText("Company brief (Markdown)");
    const markdown = "x".repeat(BOARD_BRIEF_PACK_CHARS + 25);
    fireEvent.change(box, { target: { value: markdown } });
    expect(screen.getByRole("status").textContent).toContain("The board reads the first 12,000 characters.");
    expect(screen.getByRole("status").textContent).toContain("25 characters at the end are left out.");
    fireEvent.click(screen.getByRole("button", { name: "Save brief" }));
    expect(onSave).toHaveBeenCalledWith(markdown);
  });
});
