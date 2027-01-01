import { beforeEach, describe, expect, it, vi } from "vitest";
import { mockAdminFetch, resetAdminMockState, setMockStaging } from "./mockAdminApi";

describe("mockAdminFetch", () => {
  beforeEach(() => {
    resetAdminMockState();
  });
  it("serves finance accounts used by the Accounts tab", async () => {
    const res = await mockAdminFetch("/v1/admin/finance");
    expect(res.ok).toBe(true);
    const body = (await res.json()) as { accountRecords: readonly { id: string }[] };
    expect(body.accountRecords.map((r) => r.id)).toContain("ac-1");
  });

  it("serves stored versions for finance records that have a history", async () => {
    const sheet = await mockAdminFetch("/v1/admin/finance/history?sheet=accounts");
    expect(sheet.ok).toBe(true);
    const sheetBody = (await sheet.json()) as {
      items: readonly { recordId: string; changedAt: string; record?: { recordedValue?: number } }[];
    };
    const ids = new Set(sheetBody.items.map((item) => item.recordId));
    expect(ids.has("ac-1")).toBe(true);
    expect(ids.has("ac-2")).toBe(false);

    const one = await mockAdminFetch("/v1/admin/finance/history?sheet=accounts&recordId=ac-1&order=desc");
    expect(one.ok).toBe(true);
    const oneBody = (await one.json()) as {
      items: readonly { recordId: string; changedAt: string; record?: { recordedValue?: number } }[];
    };
    expect(oneBody.items.length).toBeGreaterThan(1);
    expect(oneBody.items.every((item) => item.recordId === "ac-1")).toBe(true);
    expect(oneBody.items[0]?.changedAt >= (oneBody.items[1]?.changedAt ?? "")).toBe(true);
    expect(oneBody.items[0]?.record?.recordedValue).toBeTypeOf("number");
  });

  it("rebuilds allocation rows after a thin allocations PUT", async () => {
    const before = await mockAdminFetch("/v1/admin/finance/allocations");
    const body = (await before.json()) as {
      allocationRecords: readonly {
        expenseId: string;
        description?: string;
        monthlyAmount?: number;
        accumulatedAmount: number;
        isCustomAllocation?: boolean;
      }[];
    };
    const saved = await mockAdminFetch("/v1/admin/finance/allocations", {
      method: "PUT",
      body: JSON.stringify({
        allocationRecords: body.allocationRecords.map((row) =>
          row.expenseId === "ex-4"
            ? { expenseId: row.expenseId, accumulatedAmount: 55000 }
            : row.isCustomAllocation
              ? {
                  expenseId: row.expenseId,
                  description: row.description,
                  currency: "HKD",
                  accumulatedAmount: row.accumulatedAmount,
                }
              : { expenseId: row.expenseId, accumulatedAmount: row.accumulatedAmount },
        ),
      }),
    });
    expect(saved.ok).toBe(true);
    const after = (await saved.json()) as {
      allocationRecords: readonly {
        expenseId: string;
        description: string;
        monthlyAmount: number;
        accumulatedAmount: number;
        isCustomAllocation?: boolean;
      }[];
    };
    const school = after.allocationRecords.find((row) => row.expenseId === "ex-4");
    expect(school?.description).toBe("School fees");
    expect(school?.monthlyAmount).toBe(13750);
    expect(school?.accumulatedAmount).toBe(55000);
    expect(after.allocationRecords.some((row) => row.expenseId === "custom-1")).toBe(true);
    expect(after.allocationRecords.find((row) => row.expenseId === "custom-1")?.description).toBe(
      "Japan trip",
    );
  });

  it("drops a stored allocation after its expense is no longer allocated", async () => {
    const finance = await mockAdminFetch("/v1/admin/finance");
    const body = (await finance.json()) as {
      expenseRecords: readonly Record<string, unknown>[];
    };
    const saved = await mockAdminFetch("/v1/admin/finance/expenses", {
      method: "PUT",
      body: JSON.stringify({
        expenseRecords: body.expenseRecords.map((row) =>
          row.id === "ex-4" ? { ...row, isAllocate: false } : row,
        ),
      }),
    });
    expect(saved.ok).toBe(true);
    const allocations = await mockAdminFetch("/v1/admin/finance/allocations");
    const after = (await allocations.json()) as {
      allocationRecords: readonly { expenseId: string; isCustomAllocation?: boolean }[];
    };
    expect(after.allocationRecords.some((row) => row.expenseId === "ex-4")).toBe(false);
    expect(after.allocationRecords.some((row) => row.expenseId === "custom-1")).toBe(true);
  });

  it("stamps lastUpdated on a changed finance row and keeps it on the others", async () => {
    const before = await mockAdminFetch("/v1/admin/finance/accounts");
    const body = (await before.json()) as {
      accountRecords: readonly { id: string; description: string; lastUpdated?: string }[];
    };
    const monzoDate = body.accountRecords.find((row) => row.id === "ac-2")?.lastUpdated;
    const saved = await mockAdminFetch("/v1/admin/finance/accounts", {
      method: "PUT",
      body: JSON.stringify({
        accountRecords: body.accountRecords.map((row) =>
          row.id === "ac-1" ? { ...row, description: "HSBC renamed", lastUpdated: undefined } : row,
        ),
      }),
    });
    expect(saved.ok).toBe(true);
    const after = (await saved.json()) as {
      accountRecords: readonly { id: string; lastUpdated?: string }[];
    };
    const today = new Date().toISOString().slice(0, 10);
    expect(after.accountRecords.find((row) => row.id === "ac-1")?.lastUpdated).toBe(today);
    expect(after.accountRecords.find((row) => row.id === "ac-2")?.lastUpdated).toBe(monzoDate);
  });

  it("serves listing and partnership progress", async () => {
    const res = await mockAdminFetch("/v1/admin/siutindei/board/progress");
    expect(res.ok).toBe(true);
    const body = (await res.json()) as {
      listings: { activities: number; hasPhotoAvg?: number; byDistrict: { hasPhotoAvg?: number }[] };
      bottlenecks: unknown[];
    };
    expect(body.listings.activities).toBe(12);
    expect(body.listings.hasPhotoAvg).toBe(0.2);
    expect(body.listings.byDistrict[0]?.hasPhotoAvg).toBe(0.5);
    expect(body.bottlenecks.length).toBeGreaterThan(0);
  });

  it("serves the OpenRouter usage split for the LX Software dashboard", async () => {
    const res = await mockAdminFetch("/v1/admin/openrouter/usage?from=2026-07-01&to=2026-07-31");
    expect(res.ok).toBe(true);
    const body = (await res.json()) as {
      from: string;
      to: string;
      payer: { id: string };
      apps: readonly { id: string; cost: number; ingestUsage?: boolean }[];
    };
    expect(body.from).toBe("2026-07-01");
    expect(body.to).toBe("2026-07-31");
    expect(body.payer.id).toBe("lxSoftware");
    expect(body.apps.map((app) => app.id)).toEqual(
      expect.arrayContaining([
        "statement-parser",
        "executive-board",
        "evolvesprouts",
        "siutindei",
        "openrouter-other",
        "or-key:scratch",
      ]),
    );
    const sprouts = body.apps.find((app) => app.id === "evolvesprouts");
    expect(sprouts?.cost).toBeGreaterThan(0);
    expect(sprouts?.ingestUsage).toBe(true);
  });

  it("serves the AWS cost split for the LX Software dashboard", async () => {
    const res = await mockAdminFetch("/v1/admin/aws/usage?from=2026-07-01&to=2026-07-31");
    expect(res.ok).toBe(true);
    const body = (await res.json()) as {
      from: string;
      to: string;
      payer: { id: string };
      companies: readonly { id: string; usd: number }[];
    };
    expect(body.from).toBe("2026-07-01");
    expect(body.to).toBe("2026-07-31");
    expect(body.payer.id).toBe("lxSoftware");
    expect(body.companies.map((row) => row.id)).toEqual([
      "lxSoftware",
      "evolveSprouts",
      "siuTinDei",
      "findingAlpha",
      "unallocated",
    ]);
    const pdf = await mockAdminFetch("/v1/admin/aws/usage/pdf");
    expect(pdf.ok).toBe(true);
    expect(pdf.headers.get("Content-Type")).toBe("application/pdf");
  });

  it("starts staging behind main and Sync from main makes it promotable", async () => {
    const beforeRes = await mockAdminFetch("/v1/admin/siutindei/board/code/staging");
    expect(beforeRes.ok).toBe(true);
    const before = (await beforeRes.json()) as {
      staging: { behindBy?: number; canPromote?: boolean; commits?: readonly { message?: string }[] };
    };
    expect(before.staging.commits?.[0]?.message).toMatch(/board: #42 add booking/);
    if ((before.staging.behindBy ?? 0) > 0) {
      expect(before.staging.canPromote).toBe(false);
    }

    const syncRes = await mockAdminFetch("/v1/admin/siutindei/board/code/sync-staging", { method: "POST" });
    expect(syncRes.ok).toBe(true);
    const synced = (await syncRes.json()) as {
      ok?: boolean;
      alreadyCurrent?: boolean;
      preview?: { behindBy?: number; canPromote?: boolean };
    };
    expect(synced.ok).toBe(true);
    expect(synced.preview?.behindBy).toBe(0);
    expect(synced.preview?.canPromote).toBe(true);

    const afterRes = await mockAdminFetch("/v1/admin/siutindei/board/code/staging");
    const after = (await afterRes.json()) as {
      staging: { behindBy?: number; canPromote?: boolean; commits?: readonly { message?: string }[] };
    };
    expect(after.staging.behindBy).toBe(0);
    expect(after.staging.canPromote).toBe(true);
    expect(after.staging.commits?.[0]?.message).toMatch(/board: #42 add booking/);

    const againRes = await mockAdminFetch("/v1/admin/siutindei/board/code/sync-staging", { method: "POST" });
    const again = (await againRes.json()) as { alreadyCurrent?: boolean };
    expect(again.alreadyCurrent).toBe(true);
  });

  it("resets staging when the only commits ahead are sync merges", async () => {
    setMockStaging({
      status: "ahead",
      behindBy: 0,
      aheadBy: 6,
      canPromote: false,
      syncOnly: true,
      commits: [{ sha: "abc12345", message: "board: sync staging with main" }],
    });
    const syncRes = await mockAdminFetch("/v1/admin/siutindei/board/code/sync-staging", { method: "POST" });
    const synced = (await syncRes.json()) as {
      reset?: boolean;
      preview?: { aheadBy?: number; canPromote?: boolean; syncOnly?: boolean };
    };
    expect(synced.reset).toBe(true);
    expect(synced.preview?.aheadBy).toBe(0);
    expect(synced.preview?.canPromote).toBe(false);
    expect(synced.preview?.syncOnly).toBe(false);
  });

  it("previews a catalog sheet and refuses import while the kill switch is off", async () => {
    const previewRes = await mockAdminFetch("/v1/admin/siutindei/board/catalog/preview", {
      method: "POST",
      body: JSON.stringify({ taskId: "task-catalog", remote: true }),
    });
    expect(previewRes.ok).toBe(true);
    const preview = (await previewRes.json()) as {
      preview: { ok?: boolean; importEnabled?: boolean; district?: string; dryRun?: { mode?: string } };
    };
    expect(preview.preview.ok).toBe(true);
    expect(preview.preview.importEnabled).toBe(false);
    expect(preview.preview.district).toBe("Eastern");
    expect(preview.preview.dryRun?.mode).toBe("remote");

    const importRes = await mockAdminFetch("/v1/admin/siutindei/board/catalog/import", {
      method: "POST",
      body: JSON.stringify({ taskId: "task-catalog" }),
    });
    expect(importRes.status).toBe(409);

    const skipRes = await mockAdminFetch("/v1/admin/siutindei/board/catalog/skip", {
      method: "POST",
      body: JSON.stringify({ taskId: "task-catalog" }),
    });
    expect(skipRes.ok).toBe(true);
    const skipped = (await skipRes.json()) as { skipped?: boolean; task?: { status?: string } };
    expect(skipped.skipped).toBe(true);
    expect(skipped.task?.status).toBe("delivered");

    const sourcesRes = await mockAdminFetch("/v1/admin/siutindei/board/catalog/sources");
    expect(sourcesRes.ok).toBe(true);
    const sources = (await sourcesRes.json()) as { launchTarget?: number; sources?: { id: string }[] };
    expect(sources.launchTarget).toBe(1000);
    expect(sources.sources?.some((row) => row.id === "lcsd")).toBe(true);
    const swd = sources.sources?.find((row) => row.id === "swd") as
      | { job?: { phase?: string; action?: string; offset?: number; remaining?: number } }
      | undefined;
    expect(swd?.job).toEqual({ phase: "running", action: "ingest", offset: 500, remaining: 200 });

    const previewBulk = await mockAdminFetch("/v1/admin/siutindei/board/catalog/bulk/lcsd/preview", { method: "POST", body: "{}" });
    expect(previewBulk.ok).toBe(true);
    const sourcesAfter = await mockAdminFetch("/v1/admin/siutindei/board/catalog/sources");
    const sourcesAfterBody = (await sourcesAfter.json()) as {
      sources?: { id: string; job?: { phase?: string; action?: string } | null }[];
    };
    expect(sourcesAfterBody.sources?.find((row) => row.id === "lcsd")?.job).toEqual({
      phase: "queued",
      action: "preview",
    });

    const reimportRes = await mockAdminFetch("/v1/admin/siutindei/board/catalog/reimport", {
      method: "POST",
      body: JSON.stringify({ taskId: "task-catalog-imported" }),
    });
    expect(reimportRes.ok).toBe(true);
  });

  it("hides archived DMARC reports from the inbox and unread count", async () => {
    const inbox = await mockAdminFetch("/v1/admin/siutindei/board/mail");
    expect(inbox.ok).toBe(true);
    const inboxBody = (await inbox.json()) as {
      threads: readonly { subject: string; disposition?: string }[];
      mailboxes: readonly { unreadCount: number }[];
    };
    expect(inboxBody.threads.map((t) => t.subject)).toEqual(["Saturday swimming availability"]);
    expect(inboxBody.threads.some((t) => t.disposition === "archived")).toBe(false);
    expect(inboxBody.mailboxes[0]?.unreadCount).toBe(1);

    const archived = await mockAdminFetch("/v1/admin/siutindei/board/mail?archived=1");
    const archivedBody = (await archived.json()) as { threads: readonly { subject: string }[] };
    expect(archivedBody.threads.map((t) => t.subject)).toEqual(["Report Domain: siutindei.com"]);
  });

  it("returns 404 for unknown paths", async () => {
    const res = await mockAdminFetch("/no-such-route");
    expect(res.status).toBe(404);
  });

  it("persists staff.maxRunningTasks on PUT /v1/admin/siutindei/board/settings", async () => {
    const put = await mockAdminFetch("/v1/admin/siutindei/board/settings", {
      method: "PUT",
      body: JSON.stringify({ staff: { enabled: true, maxRunningTasks: 8, dailyBudgetUsd: 20 } }),
    });
    expect(put.ok).toBe(true);
    const saved = (await put.json()) as { settings: { staff: { maxRunningTasks: number } } };
    expect(saved.settings.staff.maxRunningTasks).toBe(8);
    const get = await mockAdminFetch("/v1/admin/siutindei/board");
    const overview = (await get.json()) as { settings: { staff: { maxRunningTasks: number } } };
    expect(overview.settings.staff.maxRunningTasks).toBe(8);
  });

  it("persists staff.modelBySeat on PUT /v1/admin/siutindei/board/settings", async () => {
    const put = await mockAdminFetch("/v1/admin/siutindei/board/settings", {
      method: "PUT",
      body: JSON.stringify({
        staff: { enabled: true, maxRunningTasks: 6, dailyBudgetUsd: 20, modelBySeat: { "engineer-1": "qwen/qwen-2.5-72b-instruct" } },
      }),
    });
    const saved = (await put.json()) as { settings: { staff: { modelBySeat?: Record<string, string> } } };
    expect(saved.settings.staff.modelBySeat?.["engineer-1"]).toBe("qwen/qwen-2.5-72b-instruct");
  });

  it("posts New task prNumber as a revision eventRef and omits it when empty", async () => {
    const withPr = await mockAdminFetch("/v1/admin/siutindei/board/tasks", {
      method: "POST",
      body: JSON.stringify({
        assignee: "engineer-1",
        brief: "Fix the two failing resolver tests on PR #501.",
        deliverableType: "pr",
        slaHours: 24,
        prNumber: 501,
        issueNumber: 489,
      }),
    });
    expect(withPr.status).toBe(201);
    const created = (await withPr.json()) as {
      task: { eventRef?: { kind?: string; prNumber?: number; issueNumber?: number } | null };
    };
    expect(created.task.eventRef).toEqual(
      expect.objectContaining({ kind: "code-implement", prNumber: 501, issueNumber: 489 }),
    );

    const withoutPr = await mockAdminFetch("/v1/admin/siutindei/board/tasks", {
      method: "POST",
      body: JSON.stringify({
        assignee: "support",
        brief: "Write a weekly note",
        deliverableType: "markdown",
        slaHours: 24,
      }),
    });
    expect(withoutPr.status).toBe(201);
    const plain = (await withoutPr.json()) as { task: { eventRef?: unknown } };
    expect(plain.task.eventRef).toBeNull();
  });

  it("persists an optional district on a listingsIndex watch", async () => {
    const created = await mockAdminFetch("/v1/admin/siutindei/board/watchlist", {
      method: "POST",
      body: JSON.stringify({
        name: "Classbee Tung Chung",
        kind: "listingsIndex",
        urls: ["https://classbee.hk/activities/area/tung_chung"],
        district: "Islands",
      }),
    });
    expect(created.status).toBe(201);
    const body = (await created.json()) as { watch: { watchId: string; district?: string } };
    expect(body.watch.district).toBe("Islands");
    const updated = await mockAdminFetch(`/v1/admin/siutindei/board/watchlist/${body.watch.watchId}`, {
      method: "PUT",
      body: JSON.stringify({ district: "" }),
    });
    expect(updated.status).toBe(200);
    const next = (await updated.json()) as { watch: { district?: string } };
    expect(next.watch.district).toBeUndefined();
  });

  it("serves the Finding Alpha book and accepts an expense", async () => {
    const book = await mockAdminFetch("/v1/admin/findingalpha");
    expect(book.ok).toBe(true);
    const bookBody = (await book.json()) as { data: { lines: { id: string; type: string }[] } };
    expect(bookBody.data.lines.map((line) => line.id)).toEqual(["fa-1", "fa-2"]);

    const saved = await mockAdminFetch("/v1/admin/findingalpha", {
      method: "PUT",
      body: JSON.stringify({
        ...bookBody.data,
        lines: bookBody.data.lines.filter((line) => line.type === "expenditure"),
      }),
    });
    expect(saved.ok).toBe(true);
    const next = (await saved.json()) as { data: { lines: { id: string }[] } };
    expect(next.data.lines.map((line) => line.id)).toEqual(["fa-2"]);
  });

  it("serves the Evolve Sprouts book and refuses edits", async () => {
    const book = await mockAdminFetch("/v1/admin/evolvesprouts");
    expect(book.ok).toBe(true);
    const bookBody = (await book.json()) as { data: { lines: { id: string }[] } };
    expect(bookBody.data.lines.map((line) => line.id)).toEqual(["es-inv-1", "es-exp-1", "es-ref-1"]);

    const summary = await mockAdminFetch("/v1/admin/evolvesprouts/summary");
    expect(summary.ok).toBe(true);
    const summaryBody = (await summary.json()) as { openInvoices: number; submittedExpenses: number; paidExpenses: number };
    expect(summaryBody.openInvoices).toBe(3);
    expect(summaryBody.submittedExpenses).toBe(2);
    expect(summaryBody.paidExpenses).toBe(4);

    const synced = await mockAdminFetch("/v1/admin/evolvesprouts/sync", { method: "POST" });
    expect(synced.ok).toBe(true);
    const syncedBody = (await synced.json()) as { syncedAt: string | null };
    expect(syncedBody.syncedAt).toBeTruthy();

    const denied = await mockAdminFetch("/v1/admin/evolvesprouts", {
      method: "PUT",
      body: JSON.stringify({ lines: [] }),
    });
    expect(denied.status).toBe(403);
    const still = await mockAdminFetch("/v1/admin/evolvesprouts");
    const stillBody = (await still.json()) as { data: { lines: { id: string }[] } };
    expect(stillBody.data.lines).toHaveLength(3);

    const lx = await mockAdminFetch("/v1/admin/lx-software", {
      method: "PUT",
      body: JSON.stringify({
        defaultCurrency: "HKD",
        float: { amount: 0, currency: "HKD" },
        lines: [],
      }),
    });
    expect(lx.ok).toBe(true);
  });

  it("moves an LX Software expense onto Finding Alpha", async () => {
    const moved = await mockAdminFetch("/v1/admin/finance/move-expense", {
      method: "POST",
      body: JSON.stringify({ from: "lxSoftware", to: "findingAlpha", lineId: "lx-2" }),
    });
    expect(moved.status).toBe(200);
    const lx = await mockAdminFetch("/v1/admin/lx-software");
    const lxBody = (await lx.json()) as { data: { lines: { id: string }[] } };
    expect(lxBody.data.lines.map((line) => line.id)).toEqual(["lx-1"]);
    const alpha = await mockAdminFetch("/v1/admin/findingalpha");
    const alphaBody = (await alpha.json()) as { data: { lines: { id: string; description: string }[] } };
    expect(alphaBody.data.lines.map((line) => line.description)).toEqual([
      "Paper fill — sample account",
      "Market data — sample vendor",
      "Company secretary annual fee",
    ]);
    const denied = await mockAdminFetch("/v1/admin/finance/move-expense", {
      method: "POST",
      body: JSON.stringify({ from: "evolveSprouts", to: "findingAlpha", lineId: "es-exp-1" }),
    });
    expect(denied.status).toBe(403);
  });

  it("serves Frankfurter-shaped FX rows (1 base = rate quote)", async () => {
    const res = await mockAdminFetch("/v1/admin/fx/rates?base=HKD&quotes=USD");
    expect(res.ok).toBe(true);
    const rows = (await res.json()) as readonly {
      base: string;
      quote: string;
      rate: number;
    }[];
    expect(rows).toHaveLength(1);
    expect(rows[0]?.base).toBe("HKD");
    expect(rows[0]?.quote).toBe("USD");
    expect(rows[0]?.rate).toBeCloseTo(1 / 7.8, 6);
  });

  it("serves the LinkedIn dashboard plan without the overview", async () => {
    const res = await mockAdminFetch("/v1/admin/lx-software/linkedin?view=plan");
    expect(res.ok).toBe(true);
    const body = (await res.json()) as {
      planned: number;
      overdue: number;
      nextEmptySlot: string | null;
      recommendedVoice?: string;
    };
    expect(body.planned).toBe(0);
    expect(body.overdue).toBe(0);
    expect(body.nextEmptySlot).toEqual(expect.any(String));
    expect(body.recommendedVoice).toBeUndefined();
  });

  it("persists the LinkedIn draft OpenRouter model", async () => {
    const overview = (await (await mockAdminFetch("/v1/admin/lx-software/linkedin")).json()) as {
      settings: { model: string; notifyEmail: string };
      defaultModel: string;
    };
    expect(overview.settings.model).toBe("");
    expect(overview.defaultModel).toBe("mistralai/mistral-large-4-0");
    const put = await mockAdminFetch("/v1/admin/lx-software/linkedin/settings", {
      method: "PUT",
      body: JSON.stringify({
        ...overview.settings,
        notifyEmail: "owner@example.com",
        model: "openai/gpt-4.1-mini",
      }),
    });
    expect(put.ok).toBe(true);
    const saved = (await put.json()) as { settings: { model: string; notifyEmail: string } };
    expect(saved.settings.model).toBe("openai/gpt-4.1-mini");
    expect(saved.settings.notifyEmail).toBe("owner@example.com");
  });

  it("persists a starred LinkedIn draft", async () => {
    const listed = (await (await mockAdminFetch("/v1/admin/lx-software/linkedin/posts")).json()) as {
      items: { postId: string; starred?: boolean }[];
    };
    const draft = listed.items.find((row) => row.postId === "li_hook");
    expect(draft?.starred).toBeFalsy();
    const put = await mockAdminFetch("/v1/admin/lx-software/linkedin/posts/li_hook", {
      method: "PUT",
      body: JSON.stringify({ starred: true }),
    });
    expect(put.ok).toBe(true);
    const saved = (await put.json()) as { item: { starred: boolean; status: string } };
    expect(saved.item.starred).toBe(true);
    expect(saved.item.status).toBe("drafted");
    const again = (await (await mockAdminFetch("/v1/admin/lx-software/linkedin/posts")).json()) as {
      items: { postId: string; starred?: boolean }[];
    };
    expect(again.items.find((row) => row.postId === "li_hook")?.starred).toBe(true);
  });

  it("serves Resume and finishes a tailor job without replacing the template", async () => {
    const overview = (await (await mockAdminFetch("/v1/admin/lx-software/resume/overview")).json()) as {
      enabled: boolean;
      templateResumeId: string;
    };
    expect(overview.enabled).toBe(true);
    expect(overview.templateResumeId).toBe("res_alex");
    const listed = (await (await mockAdminFetch("/v1/admin/lx-software/resume/resumes")).json()) as {
      items: { title: string; paragraphs?: unknown }[];
    };
    expect(listed.items[0]?.title).toBe("Alex Example");
    expect(listed.items[0]?.paragraphs).toBeUndefined();
    const detail = (await (await mockAdminFetch("/v1/admin/lx-software/resume/resumes/res_alex")).json()) as {
      item: { paragraphs: { text: string }[] };
    };
    expect(detail.item.paragraphs[0]?.text).toBe("Alex Example");

    vi.useFakeTimers();
    try {
      const queued = await mockAdminFetch("/v1/admin/lx-software/resume/tailor", {
        method: "POST",
        body: JSON.stringify({
          templateId: "res_alex",
          posting: { title: "Engineer", company: "Northwind", adText: "Billing export for Northwind." },
          addToTracker: true,
        }),
      });
      expect(queued.status).toBe(202);
      const queuedBody = (await queued.json()) as { job: { jobId: string; status: string } };
      expect(queuedBody.job.status).toBe("queued");
      await vi.advanceTimersByTimeAsync(2000);
      const done = (await (await mockAdminFetch(`/v1/admin/lx-software/resume/jobs/${queuedBody.job.jobId}`)).json()) as {
        job: { status: string; findings: string[]; resumeIds: string[] };
      };
      expect(done.job.status).toBe("done");
      expect(done.job.resumeIds).toHaveLength(1);
      expect(done.job.findings[0]).toContain("summary");
      const after = (await (await mockAdminFetch("/v1/admin/lx-software/resume/overview")).json()) as {
        templateResumeId: string;
      };
      expect(after.templateResumeId).toBe("res_alex");
    } finally {
      vi.useRealTimers();
    }
  });
});
