import { expect, type Page } from "@playwright/test";
import { faHome } from "../src/lib/fa/home";

/** Home -> «گیمینگ» -> the first game chip -> «پیدا کردن بهترین سیستم» -> /build with cards. */
export async function searchGamingBuild(page: Page): Promise<void> {
  await page.goto("/");
  const usage = page.getByRole("group", { name: faHome.usageQuestion });
  await usage.getByRole("button", { name: faHome.usage.gaming, exact: true }).click();
  const game = page.locator('[data-step="games"] button[aria-pressed]').first();
  await expect(game).toBeVisible();
  await game.click();
  await page.getByRole("button", { name: faHome.submit }).click();
  await page.waitForURL(/\/build\?/);
  await expect(page.getByTestId("rec-card").first()).toBeVisible();
}
