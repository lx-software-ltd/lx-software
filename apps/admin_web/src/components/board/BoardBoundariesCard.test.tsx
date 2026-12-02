import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DEFAULT_BOARD_BOUNDARIES, type BoardBoundaries } from "../../lib/boardModel";
import { BoardBoundariesCard } from "./BoardBoundariesCard";

describe("BoardBoundariesCard", () => {
  it("resyncs the draft when query data changes", () => {
    const onSave = vi.fn();
    const first: BoardBoundaries = {
      ...DEFAULT_BOARD_BOUNDARIES,
      reply: { ...DEFAULT_BOARD_BOUNDARIES.reply, tone: "First tone" },
    };
    const { rerender } = render(
      <BoardBoundariesCard boundaries={first} version={1} isSaving={false} onSave={onSave} />
    );
    expect(screen.getByLabelText("Tone")).toHaveValue("First tone");
    const second: BoardBoundaries = {
      ...DEFAULT_BOARD_BOUNDARIES,
      reply: { ...DEFAULT_BOARD_BOUNDARIES.reply, tone: "Updated from query" },
    };
    rerender(<BoardBoundariesCard boundaries={second} version={2} isSaving={false} onSave={onSave} />);
    expect(screen.getByLabelText("Tone")).toHaveValue("Updated from query");
  });

  it("keeps a new line so the next keyword is not glued to the last", () => {
    const onSave = vi.fn();
    render(
      <BoardBoundariesCard boundaries={DEFAULT_BOARD_BOUNDARIES} version={4} isSaving={false} onSave={onSave} />,
    );
    const box = screen.getByRole("textbox", { name: "Escalation keywords" });
    const saved = DEFAULT_BOARD_BOUNDARIES.escalation.keywords.join("\n");
    fireEvent.change(box, { target: { value: `${saved}\n` } });
    expect(box).toHaveValue(`${saved}\n`);
    expect(screen.getByRole("button", { name: "Save boundaries" })).toBeDisabled();
    fireEvent.change(box, { target: { value: `${saved}\n  allergy  ` } });
    fireEvent.click(screen.getByRole("button", { name: "Save boundaries" }));
    const [sent, version] = onSave.mock.calls[0];
    expect(version).toBe(4);
    expect(sent.escalation.keywords).toEqual([...DEFAULT_BOARD_BOUNDARIES.escalation.keywords, "allergy"]);
    expect(sent.escalation.keywords.at(-2)).toBe("unsubscribe me from everything");
  });
});
