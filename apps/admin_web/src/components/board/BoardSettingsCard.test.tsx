import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { boardOverviewFixture } from "../../lib/mock/fixtures";
import { BoardSettingsCard } from "./BoardSettingsCard";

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
});
