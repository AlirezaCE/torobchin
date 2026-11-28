import { expect, test } from "@playwright/test";
import { faBuild } from "../src/lib/fa/build";
import { faSaved } from "../src/lib/fa/saved";
import { faSwap } from "../src/lib/fa/swap";
import { searchGamingBuild } from "./helpers";

// Nothing here depends on exact prices or on which parts the recommender picks.

test("home -> usage + game -> submit -> three recommendation cards", async ({ page }) => {
  await searchGamingBuild(page);
  await expect(page.getByTestId("rec-card")).toHaveCount(3);
  // exactly one card is the selected one
  await expect(page.locator('[data-testid="rec-card"][aria-current="true"]')).toHaveCount(1);
});

test("selecting another card changes the parts list", async ({ page }) => {
  await searchGamingBuild(page);
  const heading = page.getByRole("heading", { level: 2, name: /^قطعات سیستم/ });
  const list = page.getByTestId("parts-list");
  const headingBefore = await heading.innerText();
  const partsBefore = await list.innerText();

  await page
    .locator('[data-testid="rec-card"]:not([aria-current="true"])')
    .first()
    .getByRole("button", { name: faBuild.showParts })
    .click();

  await expect(heading).not.toHaveText(headingBefore);
  await expect.poll(() => list.innerText()).not.toBe(partsBefore);
  await expect(page.locator('[data-testid="rec-card"][aria-current="true"]')).toHaveCount(1);
});

test("swap dialog: Esc closes it and focus returns to the opener", async ({ page }) => {
  await searchGamingBuild(page);
  const opener = page.getByTestId("parts-list").getByRole("button", { name: faSwap.button }).first();
  await opener.focus();
  await opener.press("Enter");
  const dialog = page.locator("dialog[open]");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(opener).toBeFocused();
});

test("save a build -> /saved lists it -> remove it", async ({ page }) => {
  await searchGamingBuild(page);
  const selected = page.locator('[data-testid="rec-card"][aria-current="true"]');
  await selected.getByRole("button", { name: /^ذخیره سیستم/ }).click();

  await page.goto("/saved");
  const saved = page.locator("article");
  await expect(saved).toHaveCount(1);

  await saved.getByRole("button", { name: /^حذف/ }).click();
  await expect(page.getByRole("heading", { name: faSaved.emptyTitle })).toBeVisible();
});
