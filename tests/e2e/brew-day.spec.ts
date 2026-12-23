import { expect, test } from "@playwright/test";

import { createLegacyRecipe, signIn } from "./helpers";

test("brew day: start from the recipe, log the mash, pause the timer, get advice", async ({ page }) => {
  const name = `Brew Day ${Date.now()}`;
  await signIn(page);
  await createLegacyRecipe(page, name);
  await page.goto("/");
  await page.getByLabel("Search recipes").fill(name);
  await page.getByRole("row").filter({ hasText: name }).first().click();
  await page.getByRole("button", { name: "Start brew day" }).click();
  await expect(page.getByRole("heading", { name: /^Brew day/ })).toBeVisible({ timeout: 20_000 });

  await page.getByRole("tab", { name: /^Mash/ }).click();
  const rest = page.locator(".bd-step").filter({ has: page.getByLabel("Mash pH") });
  await rest.getByRole("button", { name: /^Start/ }).click();
  await rest.getByRole("button", { name: "Pause" }).click();
  await expect(rest.getByRole("button", { name: "Resume" })).toBeVisible();
  await rest.getByPlaceholder("Temp °F").fill("145");
  await rest.getByRole("button", { name: "Add reading" }).click();
  await expect(rest.getByText("7.0°F below the 152°F target")).toBeVisible();
  await expect(rest.getByText("What to do").first()).toBeVisible();

  const saved = page.waitForResponse((r) => r.url().includes("/brew-day") && r.request().method() === "PATCH");
  await rest.getByRole("button", { name: "Resume" }).click();
  await saved;
  await page.getByRole("button", { name: /^Temperature in/ }).click();
  await expect(rest.locator(".bd-reading strong")).toHaveText("62.8°C");
  await page.reload();
  await page.getByRole("tab", { name: /^Mash/ }).click();
  await expect(rest.locator(".bd-reading strong")).toHaveText("62.8°C");
});
