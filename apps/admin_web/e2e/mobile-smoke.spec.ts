import { expect, test, type Page } from "@playwright/test";

async function selectBoardSection(page: Page, id: string): Promise<void> {
  const select = page.locator("#board-section-select");
  await expect(async () => {
    await select.selectOption(id);
    await expect(select).toHaveValue(id, { timeout: 500 });
  }).toPass();
}

async function pageHasHorizontalOverflow(page: Page): Promise<boolean> {
  return page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
  );
}

test.describe("admin viewport smoke", () => {
  test("phone pages sit under a full-width top bar", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "phone", "the burger bar is phone-only");
    await page.goto("/banking");
    await expect(page.getByRole("button", { name: "Open navigation menu" })).toBeVisible();
    const viewport = page.viewportSize();
    expect(viewport).not.toBeNull();
    const topbar = await page.locator(".admin-topbar").boundingBox();
    const main = await page.locator(".admin-main").boundingBox();
    const connect = await page.getByRole("button", { name: "Connect a bank" }).boundingBox();
    expect(topbar).not.toBeNull();
    expect(main).not.toBeNull();
    expect(connect).not.toBeNull();
    expect(topbar!.x).toBeLessThanOrEqual(1);
    expect(topbar!.width).toBeGreaterThanOrEqual(viewport!.width - 1);
    expect(main!.x).toBeLessThanOrEqual(1);
    expect(main!.width).toBeGreaterThanOrEqual(viewport!.width - 1);
    expect(main!.y).toBeGreaterThanOrEqual(topbar!.y + topbar!.height - 1);
    expect(connect!.y).toBeGreaterThanOrEqual(topbar!.y + topbar!.height - 1);
    expect(connect!.x).toBeGreaterThan(8);
    expect(connect!.x).toBeLessThan(48);
    await expect(page.locator(".admin-topbar-brand")).toHaveCount(0);
  });

  test("dashboard loads fixture summaries", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText("LX Software net")).toBeVisible();
    await expect(page.getByText("Siu Tin Dei net")).toBeVisible();
    await expect(page.getByText("Evolve Sprouts net")).toBeVisible();
    await expect(page.getByText("Finding Alpha net")).toBeVisible();
    const productNav = page.locator(".admin-sidebar .admin-nav-group").nth(1).locator(".admin-nav-label");
    await expect(productNav).toHaveText([
      "House Finance",
      "LX Software",
      "Evolve Sprouts",
      "Siu Tin Dei",
      "Finding Alpha",
    ]);
    const siuTinDeiNet = page.locator(".admin-kpi").filter({ hasText: "Siu Tin Dei net" });
    await expect(siuTinDeiNet.locator(".admin-kpi-value")).toContainText(/HK|HKD/);
    await expect(siuTinDeiNet.getByText(/US\$|\bUSD\b/)).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Evolve Sprouts" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "About this page" })).toHaveCount(0);
    await expect(page.locator(".admin-brand, .admin-topbar-brand")).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Hillmarton" })).toBeVisible();
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("Evolve Sprouts lines are read-only", async ({ page }) => {
    await page.goto("/evolvesprouts");
    await expect(page.getByRole("heading", { name: "Evolve Sprouts", level: 1 })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "About this page" })).toHaveCount(0);
    await expect(page.getByRole("tab", { name: "Dashboard" })).toBeVisible();
    await expect(page.getByText("Open invoices", { exact: true })).toBeVisible();
    await expect(page.getByText("Submitted", { exact: true })).toHaveCount(0);
    await expect(page.getByText("Paid", { exact: true })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Sync now" })).toBeVisible();
    await page.getByRole("button", { name: "Sync now" }).click();
    await expect(page.getByRole("button", { name: "Sync now" })).toBeEnabled();
    await page.getByRole("tab", { name: "Expenses" }).click();
    await expect(page.getByRole("button", { name: "New expense" })).toHaveCount(0);
    await expect(page.getByText("Example Vendor INV-9")).toBeVisible();
    await expect(page.getByRole("button", { name: "Edit line" })).toHaveCount(0);
    await page.getByRole("tab", { name: "Gains" }).click();
    await expect(page.getByRole("button", { name: "New gain" })).toHaveCount(0);
    await expect(page.getByText("INV-42 Alpha School")).toBeVisible();
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("Finding Alpha expenses and gains can be edited", async ({ page }) => {
    await page.goto("/findingalpha");
    await expect(page.getByRole("heading", { name: "Finding Alpha", level: 1 })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "About this page" })).toHaveCount(0);
    await expect(page.getByRole("tab", { name: "Dashboard" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("tab", { name: "Executive Board" })).toHaveCount(0);
    await page.getByRole("tab", { name: "Expenses" }).click();
    await expect(page.getByText("Market data — sample vendor")).toBeVisible();
    await page.getByRole("button", { name: "New expense" }).click();
    await page.getByLabel("Description").fill("Sample data fee");
    await page.getByLabel("Net amount").fill("12");
    await page.getByLabel("VAT").fill("0");
    await page.getByLabel("Gross amount").fill("12");
    await page.getByRole("button", { name: "Add line" }).click();
    await expect(page.getByText("Sample data fee")).toBeVisible();
    await page.getByRole("tab", { name: "Gains" }).click();
    await expect(page.getByText("Paper fill — sample account")).toBeVisible();
    await expect(page.getByRole("button", { name: "New gain" })).toBeVisible();
    await expect(page.getByText("Sample data fee")).toHaveCount(0);
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("LX Software dashboard shows the OpenRouter bill", async ({ page }) => {
    await page.goto("/lx-software");
    await expect(page.getByRole("heading", { name: "LX Software" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "About this page" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "AWS", exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "OpenRouter", exact: true })).toBeVisible();
    const awsMonth = page.getByLabel("AWS month");
    const openrouterMonth = page.getByLabel("OpenRouter month");
    await expect(awsMonth).toBeVisible();
    await expect(openrouterMonth).toBeVisible();
    expect(await awsMonth.locator("option").count()).toBe(13);
    expect(await openrouterMonth.locator("option").count()).toBe(13);
    await expect(page.getByText(/Cost Explorer UnblendedCost/)).toBeVisible();
    await expect(page.getByText(/LX Software pays/)).toHaveCount(0);
    await expect(page.getByText("US$ 434.12 · 50.6%")).toBeVisible();
    await expect(page.getByText("US$ 420.64 · 49.0%")).toBeVisible();
    const awsCard = page.locator(".card").filter({
      has: page.getByRole("heading", { name: "AWS", exact: true }),
    });
    await expect(awsCard.locator("ul.list-unstyled.mb-3 > li > div > strong")).toHaveText([
      "LX Software",
      "Evolve Sprouts",
      "Siu Tin Dei",
      "Finding Alpha",
      "Unallocated",
    ]);
    await expect(awsCard.getByText("Finding Alpha")).toBeVisible();
    await expect(awsCard.getByText("US$ 0.00 · 0.0%")).toBeVisible();
    await expect(page.getByRole("button", { name: "Download allocation PDF" })).toBeVisible();
    await expect(page.getByText(/UTC month/)).toBeVisible();
    await expect(page.getByText("US$ 0.42")).toBeVisible();
    await expect(page.getByText("calls metered in this admin")).toBeVisible();
    await expect(page.getByText("Pulled from OpenRouter", { exact: true })).toHaveCount(2);
    await expect(page.getByText("Pulled from OpenRouter · no spend on this key yet.")).toBeVisible();
    await expect(page.getByText("scratch", { exact: true })).toBeVisible();
    await expect(page.getByText("US$ 0.11")).toBeVisible();
    await expect(page.getByText("Other", { exact: true })).toBeVisible();
    await expect(page.getByText("US$ 0.18", { exact: true })).toBeVisible();
    await expect(
      page.getByText("OpenRouter Chat and spend that is not on an API key."),
    ).toBeVisible();

    const pastKey = await awsMonth.locator("option").nth(2).getAttribute("value");
    expect(pastKey).toBeTruthy();
    await awsMonth.selectOption(pastKey!);
    await expect(page.getByText(`${pastKey}-01`)).toBeVisible();
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("LX Software LinkedIn tab lists a personal draft", async ({ page }) => {
    await page.goto("/lx-software?tab=linkedin");
    await expect(page.getByRole("tab", { name: "LinkedIn" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText("A rollback is a design decision.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Star draft" })).toHaveAttribute("aria-pressed", "false");
    await page.getByRole("button", { name: "Star draft" }).click();
    await expect(page.getByRole("button", { name: "Unstar draft" })).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: "Unstar draft" }).click();
    await expect(page.getByRole("button", { name: "Star draft" })).toHaveAttribute("aria-pressed", "false");
    await expect(page.getByLabel("Post")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "New post" })).toBeVisible();
    await page.getByRole("button", { name: "New post" }).click();
    const newPost = page.getByRole("textbox", { name: "Post" });
    await expect(newPost).toBeVisible();
    const newPostBox = await newPost.boundingBox();
    const firstDraftBox = await page.getByText("A rollback is a design decision.").boundingBox();
    expect(newPostBox).not.toBeNull();
    expect(firstDraftBox).not.toBeNull();
    expect(newPostBox!.y).toBeLessThan(firstDraftBox!.y);
    await page.getByRole("tab", { name: "Calendar" }).click();
    await expect(page.getByRole("region", { name: "LinkedIn slots" })).toBeVisible();
    await expect(page.getByRole("columnheader", { name: "Slot" })).toBeVisible();
    await page.getByRole("tab", { name: "Ideas" }).click();
    await expect(page.getByText("A rollback that took longer than the change.")).toBeVisible();
    await page.getByRole("tab", { name: "Settings" }).click();
    await expect(page.getByRole("button", { name: "Connect", exact: true })).toBeEnabled();
    await expect(page.getByRole("button", { name: "Connect analytics" })).toBeEnabled();
    await expect(page.getByText("Connect LinkedIn to post approved drafts")).toBeVisible();
    await expect(
      page.getByText(/Writes each post and, when pictures are on, the scene, expression, and caption/),
    ).toBeVisible();
    await expect(page.getByLabel("Slot hour (HKT)")).toHaveValue("8");
    await page.goto("/lx-software?tab=linkedin&section=drafts&linkedin-post=li_hook");
    await expect(page.getByLabel("Scene")).toBeVisible();
    await expect(page.getByText(/by mistralai\/mistral-large-4-0/)).toBeVisible();
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("LX Software Resume tab lists the template and the tracker", async ({ page }) => {
    await page.goto("/lx-software?tab=resume");
    await expect(page.getByRole("tab", { name: "Resume", exact: true })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText("Alex Example")).toBeVisible();
    await expect(page.locator(".badge", { hasText: "Template" })).toBeVisible();
    await page.getByRole("tab", { name: "Job tracker" }).click();
    await expect(page.getByText("Northwind")).toBeVisible();
    await page.getByRole("tab", { name: "Settings" }).click();
    await expect(page.getByLabel("Model")).toBeVisible();
    await expect(page.getByText(/Contact, education, certifications/)).toBeVisible();
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("finance accounts keep name, balance, and stale warning on phones", async ({
    page,
  }, testInfo) => {
    await page.goto("/finance");
    await expect(page.getByRole("heading", { name: "Finance", level: 1 })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "About this page" })).toHaveCount(0);
    await expect(page.getByText("HSBC HK current")).toBeVisible();
    await expect(page.getByText(/128,430/).filter({ visible: true }).first()).toBeVisible();
    await expect(page.getByText("Stale").filter({ visible: true }).first()).toBeVisible();
    await expect(page.getByRole("columnheader", { name: /Last Statement Amount/i })).toHaveCount(0);
    await expect(page.getByRole("columnheader", { name: /Billing Cycle Day/i })).toHaveCount(0);

    if (testInfo.project.name === "phone") {
      await expect(page.locator("#finance-select")).toBeVisible();
      await expect(page.getByLabel("Sort by", { exact: true })).toHaveCount(0);
      await expect(page.getByRole("button", { name: /Sort by /i })).toHaveCount(0);
      await expect(page.getByRole("columnheader", { name: /Account Type/i })).toBeHidden();
      await expect(page.getByRole("columnheader", { name: "Operations" })).toBeHidden();
    } else {
      await expect(page.getByRole("tab", { name: "Accounts" })).toBeVisible();
      await expect(page.getByRole("button", { name: /Sort by Description/i })).toBeVisible();
    }
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("investments keep current value on phones", async ({ page }, testInfo) => {
    await page.goto("/finance");
    if (testInfo.project.name === "phone") {
      await page.locator("#finance-select").selectOption("investments");
    } else {
      await page.locator("#finance-tab-investments").click();
    }
    await expect(page.getByRole("cell", { name: /Real Estate/ }).first()).toBeVisible();
    await expect(page.getByRole("columnheader", { name: /Current Value/i })).toBeVisible();
    await expect(
      page.getByText(/512,000/).filter({ visible: true }).first(),
    ).toBeVisible();
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("banking shows expiring consent on phones", async ({ page }, testInfo) => {
    await page.goto("/banking");
    await expect(page.getByRole("heading", { name: "Banking", level: 1 })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "About this page" })).toHaveCount(0);
    await expect(page.getByRole("cell", { name: /Monzo/ }).first()).toBeVisible();
    await expect(page.getByText(/Consent expires/i).filter({ visible: true }).first()).toBeVisible();
    if (testInfo.project.name === "desktop") {
      await expect(page.getByRole("columnheader", { name: /Consent valid until/i })).toBeVisible();
    }
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("assets lists inbound statement PDFs", async ({ page }, testInfo) => {
    await page.goto("/assets");
    await expect(page.getByRole("heading", { name: "Assets", level: 1 })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "About this page" })).toHaveCount(0);
    await expect(page.getByText("KDQ170167_-_Landlord_Statement.pdf")).toBeVisible();
    await expect(page.getByText("32 Hillmarton").filter({ visible: true }).first()).toBeVisible();
    if (testInfo.project.name === "phone") {
      const table = page.locator(".admin-data-table").first();
      const fileHeader = page.getByRole("columnheader", { name: "File" });
      await expect(fileHeader).toBeVisible();
      await expect(page.getByRole("columnheader", { name: "Operations" })).toBeHidden();
      const tableBox = await table.boundingBox();
      const headBox = await table.locator("thead").boundingBox();
      expect(tableBox && headBox).toBeTruthy();
      expect(headBox!.width).toBeGreaterThan(tableBox!.width * 0.95);
      expect((await fileHeader.boundingBox())!.width).toBeGreaterThan(tableBox!.width * 0.7);
    }
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });

  test("siu tin dei board sections stay reachable", async ({ page }, testInfo) => {
    await page.goto("/siutindei");
    await expect(page.getByRole("heading", { name: "Siu Tin Dei", level: 1 })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "About this page" })).toHaveCount(0);
    await expect(page.getByRole("tab", { name: "Executive Board" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await expect(page.getByRole("heading", { name: "Daily review" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Today" })).toBeVisible();
    await expect(page.getByText(/Three parent threads closed/i)).toBeVisible();
    if (testInfo.project.name === "phone") {
      await selectBoardSection(page, "review");
    } else {
      await page.getByRole("tab", { name: /Daily review/ }).click();
    }
    await expect(page.getByRole("button", { name: "Sync from main" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Promote" })).toBeVisible();
    await expect(page.getByText(/board: #42 add booking/i)).toBeVisible();
    if (testInfo.project.name === "phone") {
      await selectBoardSection(page, "progress");
    } else {
      await page.getByRole("tab", { name: /Progress/ }).click();
    }
    await expect(page.getByRole("heading", { name: "Progress" })).toHaveCount(0);
    await expect(page.getByText("Live listings", { exact: true })).toBeVisible();
    await expect(page.getByText("12 / 1000")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Bulk catalog sources" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Scan sources now" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Preview" }).first()).toBeVisible();
    await page.getByRole("button", { name: "Preview" }).first().click();
    await expect(page.getByRole("cell", { name: "Sha Tin Playhouse" })).toBeVisible();
    await expect(page.getByText(/Listing gap in Tai Po/i)).toBeVisible();
    if (testInfo.project.name === "phone") {
      await expect(page.locator("#board-section-select")).toBeVisible();
      await selectBoardSection(page, "market");
    } else {
      await expect(page.getByRole("tab", { name: /Next actions/ })).toBeVisible();
      await page.getByRole("tab", { name: /Market/ }).click();
    }
    await expect(page.getByRole("heading", { name: "Market" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Watchlist" })).toBeVisible();
    await expect(page.getByRole("cell", { name: /^Kiztopia/ })).toBeVisible();
    const watchlist = page.getByRole("region", { name: "Watchlist" });
    await expect(watchlist.getByRole("link", { name: "https://kiztopia.example/pricing" })).toBeVisible();
    await expect(page.getByRole("link", { name: "https://newkidslab.example/" })).toBeVisible();
    await expect(
      page.getByRole("listitem").getByRole("link", { name: "https://kiztopia.example/pricing" }),
    ).toBeVisible();
    if (testInfo.project.name === "phone") {
      await selectBoardSection(page, "pipeline");
    } else {
      await page.getByRole("tab", { name: /Pipeline/ }).click();
    }
    await expect(page.getByRole("heading", { name: "Pipeline" })).toHaveCount(0);
    await expect(page.getByRole("cell", { name: /Sha Tin Playhouse/ })).toBeVisible();
    if (testInfo.project.name === "phone") {
      await selectBoardSection(page, "content");
    } else {
      await page.getByRole("tab", { name: /Content/ }).click();
    }
    await expect(page.getByRole("heading", { name: "Content" })).toHaveCount(0);
    await expect(page.getByRole("row", { name: /facebook Saturday play in Sha Tin/i })).toBeVisible();
    if (testInfo.project.name === "phone") {
      await selectBoardSection(page, "calendar");
    } else {
      await page.getByRole("tab", { name: /Calendar/ }).click();
    }
    await expect(page.getByRole("heading", { name: "Calendar" })).toHaveCount(0);
    await expect(page.getByText("Approve the week's posts")).toBeVisible();
    await expect(page.getByText(/planned activities not yet added/)).toBeVisible();
    if (testInfo.project.name === "phone") {
      await selectBoardSection(page, "staff");
    } else {
      await page.getByRole("tab", { name: /Staff/ }).click();
    }
    await expect(page.getByText("Parent Support").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Run staff tick now" })).toBeVisible();
    await expect(page.getByText(/Up to 6 tasks can run at once/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Open Settings" })).toBeVisible();
    if (testInfo.project.name === "phone") {
      await selectBoardSection(page, "tasks");
    } else {
      await page.getByRole("tab", { name: /Tasks/ }).click();
    }
    await expect(page.getByText("New task")).toBeVisible();
    await expect(page.getByText(/List our three biggest monthly costs/i)).toBeVisible();
    if (testInfo.project.name === "phone") {
      await selectBoardSection(page, "approvals");
    } else {
      await page.getByRole("tab", { name: /Approvals/ }).click();
    }
    await expect(page.getByRole("heading", { name: "Approvals" })).toHaveCount(0);
    await expect(page.getByText(/Show decided/)).toBeVisible();
    await expect(page.getByLabel("Approval apr-1")).toBeVisible();
    await expect(page.getByText("Send launch confirmation to a newly onboarded provider")).toBeVisible();
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
    if (testInfo.project.name === "phone") {
      await selectBoardSection(page, "settings");
    } else {
      const tablist = page.getByRole("tablist", { name: "Board sections" });
      const lastTab = page.getByRole("tab", { name: /Settings/ });
      await lastTab.scrollIntoViewIfNeeded();
      await expect(lastTab).toBeInViewport();
      const listBox = await tablist.boundingBox();
      const tabBox = await lastTab.boundingBox();
      expect(listBox).toBeTruthy();
      expect(tabBox).toBeTruthy();
      expect(tabBox!.x + tabBox!.width).toBeLessThanOrEqual(listBox!.x + listBox!.width + 2);
      await lastTab.click();
    }
    await expect(page.getByLabel("Concurrent tasks")).toBeVisible();
    await expect(page.getByLabel("Concurrent tasks")).toHaveValue("6");
    await expect(page.getByLabel("Staff daily budget in USD")).toBeVisible();
    await expect(
      page.getByLabel("Run 3-per-district catalog micro-batch (pause while bulk import fills the catalog)"),
    ).toBeVisible();
  });

  test("deep-linked account hydrates, and a dirty switch asks first", async ({ page }) => {
    await page.goto("/finance?account=ac-1&liability=li-1");
    const description = page.getByRole("textbox", { name: "Description" });
    await expect(description).toHaveValue("HSBC HK current");
    await expect(page.getByRole("button", { name: "Update record" })).toBeVisible();
    await expect(page).toHaveURL(/account=ac-1/);
    await expect(page).not.toHaveURL(/liability=/);
    await description.fill("HSBC edited");
    await page.getByRole("row", { name: /Monzo/ }).click();
    await expect(page.getByRole("heading", { name: "Discard unsaved edits?" })).toBeVisible();
    await page.getByRole("button", { name: "Keep editing" }).click();
    await expect(description).toHaveValue("HSBC edited");
    await page.getByRole("button", { name: "Update record" }).click();
    await expect(page.getByRole("cell", { name: /HSBC edited/ }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Update record" })).toHaveCount(0);
  });

  test("an unknown account id is removed instead of opening a blank editor", async ({ page }) => {
    await page.goto("/finance?account=does-not-exist");
    await expect(page.getByRole("button", { name: "Update record" })).toHaveCount(0);
    await expect(page).not.toHaveURL(/account=/);
    await expect(page.getByText("HSBC HK current")).toBeVisible();
  });

  test("a new statement line uses an Add line button", async ({ page }, testInfo) => {
    await page.goto("/finance");
    if (testInfo.project.name === "phone") {
      await page.locator("#finance-select").selectOption("hillmarton");
    } else {
      await page.locator("#finance-tab-hillmarton").click();
    }
    await page.getByRole("button", { name: "New line" }).click();
    const addLine = page.getByRole("button", { name: "Add line" });
    await expect(addLine).toBeVisible();
    await expect(addLine).toHaveText("Add line");
    expect(await pageHasHorizontalOverflow(page)).toBe(false);
  });
});
