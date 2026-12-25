import { expect, test } from "@playwright/test";

import { createLegacyRecipe, signIn } from "./helpers";

test("the AI review is one click from the recipe, and no tab is cut off", async ({ page }) => {
  await signIn(page);
  const recipe = await createLegacyRecipe(page, `Review me ${Date.now()}`);
  for (const width of [1312, 390]) {
    await page.setViewportSize({ width, height: 830 });
    await page.goto(`/recipes/${recipe.version_id}`);
    const tabs = page.getByRole("tablist", { name: "Recipe sections" });
    await expect(tabs).toBeVisible();
    expect(await tabs.evaluate((bar) => bar.scrollWidth - bar.clientWidth)).toBeLessThanOrEqual(0);
    await page.getByRole("button", { name: "AI review", exact: true }).click();
    await expect(page.getByRole("button", { name: "Ask for a review" })).toBeInViewport();
  }
});
