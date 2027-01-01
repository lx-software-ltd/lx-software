import { expect, test } from "@playwright/test";

test.describe("finance record history", () => {
  test("shows stored versions and keeps focus on the row menu", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "desktop", "one viewport is enough for this flow");
    await page.goto("/finance?tab=accounts");
    const hsbc = page.locator("tbody tr").filter({ hasText: "HSBC HK current" }).first();
    await hsbc.getByRole("button", { name: "More actions" }).click();
    await page.getByRole("button", { name: "Show history" }).click();
    const dialog = page.getByRole("dialog", { name: "History" });
    await expect(dialog.getByRole("columnheader", { name: "Change" })).toBeVisible();
    await expect(dialog.getByText("HK$ 128,430.50")).toBeVisible();
    await dialog.getByRole("button", { name: "Close" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(hsbc.getByRole("button", { name: "More actions" })).toBeFocused();

    const monzo = page.locator("tbody tr").filter({ hasText: "Monzo" }).first();
    await monzo.getByRole("button", { name: "More actions" }).click();
    await expect(page.getByRole("button", { name: "Edit record" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Show history" })).toHaveCount(0);
  });
});
