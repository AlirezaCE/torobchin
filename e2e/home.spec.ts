import { expect, test } from "@playwright/test";
import { faHome } from "../src/lib/fa/home";
import { faTheme } from "../src/lib/fa/common";

test("theme toggle persists across a reload", async ({ page }) => {
  await page.goto("/");
  const html = page.locator("html");
  const toggle = page.getByRole("button", { name: faTheme.toggle }).first();
  await toggle.click();
  const chosen = await html.getAttribute("data-theme");
  expect(["light", "dark"]).toContain(chosen);
  await page.reload();
  await expect(html).toHaveAttribute("data-theme", chosen as string);
  // and toggling again flips it (the stored value is what is used, not the OS one)
  await page.getByRole("button", { name: faTheme.toggle }).first().click();
  const flipped = await html.getAttribute("data-theme");
  expect(flipped).not.toBe(chosen);
  await page.reload();
  await expect(html).toHaveAttribute("data-theme", flipped as string);
});

test("AI bar: /api/intent (mocked) -> the confirmation card appears", async ({ page }) => {
  await page.route("**/api/intent", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        ok: true,
        parsed: {
          usage: "gaming",
          budgetToman: 200_000_000,
          games: ["warzone"],
          apps: [],
          resolution: "1080p",
          targetFps: null,
          ram32: false,
          ramGb: 16,
          mode: "build",
        },
        approximations: [],
      }),
    });
  });
  await page.goto("/");
  const bar = page.getByRole("textbox", { name: faHome.aiPlaceholder });
  await bar.fill("یه سیستم برای وارزون تا ۲۰۰ میلیون");
  await bar.press("Enter");
  await expect(page.getByRole("heading", { name: faHome.understood })).toBeVisible();
  await expect(page.getByRole("button", { name: faHome.confirm })).toBeVisible();
  await expect(page.getByRole("button", { name: faHome.edit })).toBeVisible();
});

test("the last search comes back as a chip on the next visit", async ({ page }) => {
  await page.goto("/");
  await page
    .getByRole("group", { name: faHome.usageQuestion })
    .getByRole("button", { name: faHome.usage.gaming, exact: true })
    .click();
  await page.locator('[data-step="games"] button[aria-pressed]').first().click();
  await page.getByRole("button", { name: faHome.submit }).click();
  await page.waitForURL(/\/build\?/);

  await page.goto("/");
  const chip = page.getByRole("button", { name: /^بازگرداندن آخرین جستجو/ });
  await expect(chip).toBeVisible();
  await chip.click();
  await expect(page.getByRole("button", { name: faHome.submit })).toBeEnabled();
  await page.getByRole("button", { name: faHome.lastSearch.dismissAria }).click();
  await expect(chip).toHaveCount(0);
});
