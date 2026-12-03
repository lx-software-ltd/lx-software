import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { BoardPipelineSection } from "./BoardPipelineSection";

const prospects = [
  {
    prospectId: "pros-1",
    name: "Sha Tin Playhouse",
    type: "venue",
    district: "Sha Tin",
    stage: "qualified",
    score: 72,
  },
  {
    prospectId: "pros-2",
    name: "Stanley Swim Club",
    type: "community",
    district: "Southern",
    neighbour: "Stanley",
    stage: "qualified",
    score: 64,
  },
];

vi.mock("../../hooks/useBoardPipeline", () => ({
  useBoardPipeline: () => ({
    prospects,
    needsContact: [],
    stats: undefined,
    fetchNextPage: vi.fn(),
    hasNextPage: false,
    isLoading: false,
    isError: false,
    error: null,
    update: { mutate: vi.fn(), isPending: false, error: null },
    importCsv: { mutate: vi.fn(), isPending: false, error: null, data: null },
    merge: { mutate: vi.fn(), isPending: false, error: null },
    saveSequence: { mutate: vi.fn(), isPending: false },
  }),
  useBoardSequence: () => ({ data: { type: "provider", steps: [] } }),
}));

function renderPipeline() {
  return render(
    <MemoryRouter>
      <BoardPipelineSection />
    </MemoryRouter>,
  );
}

describe("BoardPipelineSection", () => {
  it("shows Neighbourhood between District and Score", () => {
    renderPipeline();
    const headers = screen.getAllByRole("columnheader").map((cell) => cell.textContent);
    expect(headers).toEqual(["Name", "Type", "District", "Neighbourhood", "Stage", "Score"]);
    expect(screen.getByRole("cell", { name: "Stanley" })).toBeInTheDocument();
  });

  it("filters districts by a partial name", async () => {
    const user = userEvent.setup();
    renderPipeline();
    await user.type(screen.getByLabelText("District"), "Sou");
    expect(screen.getByRole("cell", { name: /Stanley Swim Club/ })).toBeInTheDocument();
    expect(screen.queryByRole("cell", { name: /Sha Tin Playhouse/ })).not.toBeInTheDocument();
  });

  it("matches a neighbourhood typed in the district box", async () => {
    const user = userEvent.setup();
    renderPipeline();
    await user.type(screen.getByLabelText("District"), "Stanley");
    expect(screen.getByRole("cell", { name: /Stanley Swim Club/ })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Stanley" })).toBeInTheDocument();
    expect(screen.queryByRole("cell", { name: /Sha Tin Playhouse/ })).not.toBeInTheDocument();
  });
});
