import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BoardContentPlanCard } from "./BoardContentPlanCard";

const CONTENT = {
  pillars: ["activity spotlight", "district guide"],
  voice: "Helpful neighbour, not a brand.",
  languages: ["en", "zh-HK"],
  perWeek: { facebook: 7, instagram: 7, instagram_story: 7, seo: 2 },
  windowsHkt: [10, 20],
};

function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("BoardContentPlanCard", () => {
  it("shows the saved plan and waits for an edit before it can save", () => {
    render(<BoardContentPlanCard content={CONTENT} isSaving={false} onSave={vi.fn()} />);
    expect(screen.getByLabelText("Facebook posts")).toHaveValue(7);
    expect(screen.getByLabelText("Instagram stories")).toHaveValue(7);
    expect(screen.getByLabelText("Pillars")).toHaveValue("activity spotlight\ndistrict guide");
    expect(screen.getByLabelText("Voice")).toHaveValue("Helpful neighbour, not a brand.");
    expect(screen.getByText("21 social posts a week, and 2 articles.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save content plan" })).toBeDisabled();
  });

  it("saves the edited counts, pillars and voice", () => {
    const onSave = vi.fn();
    render(<BoardContentPlanCard content={CONTENT} isSaving={false} onSave={onSave} />);
    type("Facebook posts", "4");
    type("Instagram posts", "4");
    type("Instagram stories", "5");
    type("Pillars", "thursday list\n\n  founder note  \n");
    type("Voice", "A Stanley parent writing to neighbours.");
    expect(screen.getByText("13 social posts a week, and 2 articles.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save content plan" }));
    expect(onSave).toHaveBeenCalledWith({
      perWeek: { facebook: 4, instagram: 4, instagram_story: 5, seo: 2 },
      pillars: ["thursday list", "founder note"],
      voice: "A Stanley parent writing to neighbours.",
    });
  });

  it("keeps a new line while a pillar is being typed", () => {
    render(<BoardContentPlanCard content={CONTENT} isSaving={false} onSave={vi.fn()} />);
    type("Pillars", "activity spotlight\ndistrict guide\n");
    expect(screen.getByLabelText("Pillars")).toHaveValue("activity spotlight\ndistrict guide\n");
    expect(screen.getByRole("button", { name: "Save content plan" })).toBeDisabled();
  });

  it("lets a count be cleared and typed again, and does not save a blank", () => {
    const onSave = vi.fn();
    render(<BoardContentPlanCard content={CONTENT} isSaving={false} onSave={onSave} />);
    type("Facebook posts", "");
    expect(screen.getByLabelText("Facebook posts")).toHaveValue(null);
    expect(screen.getByText("Enter a number in every row.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save content plan" })).toBeDisabled();
    type("Facebook posts", "4");
    expect(screen.getByLabelText("Facebook posts")).toHaveValue(4);
    fireEvent.click(screen.getByRole("button", { name: "Save content plan" }));
    expect(onSave.mock.calls[0][0].perWeek).toEqual({ facebook: 4, instagram: 7, instagram_story: 7, seo: 2 });
  });

  it("says the plan is paused when every count is zero", () => {
    render(<BoardContentPlanCard content={CONTENT} isSaving={false} onSave={vi.fn()} />);
    for (const label of ["Facebook posts", "Instagram posts", "Instagram stories", "SEO articles"]) {
      type(label, "0");
    }
    expect(screen.getByText("Every count is 0. The weekly plan is paused.")).toBeInTheDocument();
  });

  it("shows Saving and the error from the last save", () => {
    render(<BoardContentPlanCard content={CONTENT} isSaving errorMessage="settings were updated" onSave={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled();
    expect(screen.getByText("settings were updated")).toBeInTheDocument();
  });

  it("takes the saved plan again when the query data changes", () => {
    const { rerender } = render(<BoardContentPlanCard content={CONTENT} isSaving={false} onSave={vi.fn()} />);
    type("Facebook posts", "4");
    const saved = { ...CONTENT, perWeek: { ...CONTENT.perWeek, facebook: 3 } };
    rerender(<BoardContentPlanCard content={saved} isSaving={false} onSave={vi.fn()} />);
    expect(screen.getByLabelText("Facebook posts")).toHaveValue(3);
    expect(screen.getByRole("button", { name: "Save content plan" })).toBeDisabled();
  });

  it("keeps the draft when the same plan arrives again", () => {
    const { rerender } = render(<BoardContentPlanCard content={CONTENT} isSaving={false} onSave={vi.fn()} />);
    type("Facebook posts", "4");
    rerender(<BoardContentPlanCard content={{ ...CONTENT }} isSaving={false} onSave={vi.fn()} />);
    expect(screen.getByLabelText("Facebook posts")).toHaveValue(4);
  });

  it("draws nothing when the settings carry no content plan", () => {
    const { container } = render(<BoardContentPlanCard content={undefined} isSaving={false} onSave={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});
