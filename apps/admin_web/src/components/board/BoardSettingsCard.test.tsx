import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DEFAULT_BOARD_BOUNDARIES, type BoardOverview } from "../../lib/boardModel";
import { boardOverviewFixture } from "../../lib/mock/fixtures";
import { BoardSettingsCard } from "./BoardSettingsCard";

function overviewWithTarget(qualifiedPerWeek: number): BoardOverview {
  return {
    ...boardOverviewFixture,
    settings: {
      ...boardOverviewFixture.settings,
      boundaries: {
        ...DEFAULT_BOARD_BOUNDARIES,
        outreach: {
          districtsFirst: ["Southern"],
          typesEnabled: ["provider"],
          targets: { qualifiedPerWeek },
        },
      },
    },
  };
}

function renderCard(overview: BoardOverview = boardOverviewFixture) {
  const onSave = vi.fn();
  render(
    <BoardSettingsCard
      overview={overview}
      members={boardOverviewFixture.members}
      isSaving={false}
      onSave={onSave}
      onRefreshRepo={vi.fn()}
      isRefreshingRepo={false}
    />,
  );
  return onSave;
}

const members = boardOverviewFixture.members;

describe("BoardSettingsCard", () => {
  it("exposes concurrent tasks and staff daily budget under Staff and daily review", () => {
    const onSave = vi.fn();
    render(
      <BoardSettingsCard
        overview={boardOverviewFixture}
        members={members}
        isSaving={false}
        onSave={onSave}
        onRefreshRepo={vi.fn()}
        isRefreshingRepo={false}
      />,
    );

    const target = screen.getByLabelText("Launch listing target");
    expect(target).toHaveValue(null);
    expect(target).toHaveAttribute("placeholder", "1000");
    fireEvent.change(target, { target: { value: "1200" } });
    expect(target).toHaveValue(1200);
    fireEvent.change(target, { target: { value: "" } });
    expect(target).toHaveValue(null);

    const concurrent = screen.getByLabelText("Concurrent tasks");
    expect(concurrent).toHaveValue(6);
    fireEvent.change(concurrent, { target: { value: "8" } });
    expect(concurrent).toHaveValue(8);

    const general = document.querySelector("[data-settings-column='general']");
    const operations = document.querySelector("[data-settings-column='operations']");
    expect(general).toHaveTextContent("Scheduled stand-ups");
    expect(general).toHaveTextContent("Models (OpenRouter slugs)");
    expect(general).toHaveTextContent("Daily budget");
    expect(general).not.toHaveTextContent("Known sender domains");
    expect(general).not.toHaveTextContent("Catalog");
    expect(operations).toHaveTextContent("Staff and daily review");
    expect(operations).toHaveTextContent("Catalog");
    expect(operations).toHaveTextContent("Digest email");
    expect(operations).toHaveTextContent("DMARC");
    expect(operations).toHaveTextContent("Known sender domains");
    const digestAt = operations?.textContent?.indexOf("Digest email") ?? -1;
    const dmarcAt = operations?.textContent?.indexOf("DMARC") ?? -1;
    expect(dmarcAt).toBeGreaterThan(digestAt);
    expect(operations).not.toHaveTextContent("Models (OpenRouter slugs)");
    const partnershipsAt = operations?.textContent?.indexOf("Partnerships") ?? -1;
    const catalogAt = operations?.textContent?.indexOf("Catalog") ?? -1;
    expect(partnershipsAt).toBeGreaterThan(-1);
    expect(catalogAt).toBeGreaterThan(partnershipsAt);

    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        staff: expect.objectContaining({ enabled: true, maxRunningTasks: 8, dailyBudgetUsd: 20 }),
      }),
    );
  });

  it("saves a paused catalog describe and a sender to ignore", () => {
    const onSave = vi.fn();
    render(
      <BoardSettingsCard
        overview={boardOverviewFixture}
        members={members}
        isSaving={false}
        onSave={onSave}
        onRefreshRepo={vi.fn()}
        isRefreshingRepo={false}
      />,
    );
    fireEvent.click(screen.getByLabelText("Run catalog describe"));
    fireEvent.change(screen.getByLabelText("Instagram, Page and mail senders to ignore"), {
      target: { value: "@sample_family\ndesk@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        catalog: expect.objectContaining({ enrichEnabled: false }),
        boundaries: expect.objectContaining({
          inboundIgnore: [
            expect.objectContaining({
              id: "console",
              handles: ["sample_family"],
              emails: ["desk@example.com"],
            }),
          ],
        }),
      }),
    );
  });

  it("keeps the 07:30 digest until memo mail is turned on", () => {
    const onSave = vi.fn();
    render(
      <BoardSettingsCard
        overview={boardOverviewFixture}
        members={members}
        isSaving={false}
        onSave={onSave}
        onRefreshRepo={vi.fn()}
        isRefreshingRepo={false}
      />,
    );
    const toggle = screen.getByLabelText(/Send the 250-word memo at 07:30/);
    expect(toggle).not.toBeChecked();
    fireEvent.click(toggle);
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ phase2: expect.objectContaining({ memoMail: true }) }));
  });

  it("keeps the minute cap when the field is cleared to retype", () => {
    const onSave = vi.fn();
    render(
      <BoardSettingsCard
        overview={boardOverviewFixture}
        members={members}
        isSaving={false}
        onSave={onSave}
        onRefreshRepo={vi.fn()}
        isRefreshingRepo={false}
      />,
    );
    fireEvent.change(screen.getByLabelText("Founder minutes"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Concurrent tasks"), { target: { value: "8" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({ phase2: expect.objectContaining({ minutesPerWeek: 600 }) }),
    );
    fireEvent.change(screen.getByLabelText("Founder minutes"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(onSave).toHaveBeenLastCalledWith(
      expect.objectContaining({ phase2: expect.objectContaining({ minutesPerWeek: 0 }) }),
    );
  });

  it("saves the weekly partnerships target without dropping the rest of outreach", () => {
    const onSave = renderCard(overviewWithTarget(50));
    const target = screen.getByLabelText("Qualified partnerships per week");
    expect(target).toHaveValue(50);
    expect(target).toHaveAttribute("placeholder", "15");

    fireEvent.change(target, { target: { value: "40" } });
    expect(target).toHaveValue(40);
    fireEvent.change(target, { target: { value: "501" } });
    fireEvent.change(target, { target: { value: "-1" } });
    expect(target).toHaveValue(40);

    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        boundaries: expect.objectContaining({
          outreach: expect.objectContaining({
            districtsFirst: ["Southern"],
            typesEnabled: ["provider"],
            targets: { qualifiedPerWeek: 40 },
          }),
        }),
      }),
    );
  });

  it("keeps 0 and treats a blank partnerships target as the default", () => {
    const onSave = renderCard(overviewWithTarget(50));
    const target = screen.getByLabelText("Qualified partnerships per week");

    fireEvent.change(target, { target: { value: "0" } });
    expect(target).toHaveValue(0);
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(onSave).toHaveBeenLastCalledWith(
      expect.objectContaining({
        boundaries: expect.objectContaining({
          outreach: expect.objectContaining({
            districtsFirst: ["Southern"],
            targets: { qualifiedPerWeek: 0 },
          }),
        }),
      }),
    );

    fireEvent.change(target, { target: { value: "" } });
    expect(target).toHaveValue(null);
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(onSave).toHaveBeenLastCalledWith(
      expect.objectContaining({
        boundaries: expect.objectContaining({
          outreach: expect.objectContaining({
            districtsFirst: ["Southern"],
            typesEnabled: ["provider"],
            targets: {},
          }),
        }),
      }),
    );
  });
});
