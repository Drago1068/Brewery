import { expect, test } from "@playwright/test";

import { createLegacyRecipe, signIn } from "./helpers";

test("fermentation: fermenter number, hand readings, Tilt file, forecast, final gravity", async ({ page }) => {
  const name = `Ferment ${Date.now()}`;
  await signIn(page);
  await createLegacyRecipe(page, name);
  await page.goto("/");
  await page.getByLabel("Search recipes").fill(name);
  await page.getByRole("row").filter({ hasText: name }).first().click();
  await page.getByRole("button", { name: "Start brew day" }).click();
  await expect(page.getByRole("heading", { name: /^Brew day/ })).toBeVisible({ timeout: 20_000 });

  await page.goto("/fermentation");
  const option = page.getByLabel("Batch", { exact: true }).locator("option", { hasText: name });
  await page.getByLabel("Batch", { exact: true }).selectOption(await option.getAttribute("value"));
  await page.getByLabel("Fermenter number").fill("7");
  await page.getByRole("button", { name: "Start fermentation" }).click();
  await expect(page.getByLabel("Fermenter no.")).toHaveValue("7");

  await page.getByLabel(/^Gravity \(SG\)/).fill("1.050");
  await page.getByLabel(/^Beer temp/).fill("68");
  await page.getByRole("button", { name: "Add reading" }).click();
  const log = page.locator(".ferment-log tbody tr");
  await expect(log).toHaveCount(1);
  await expect(log.first()).toContainText("7");
  await expect(log.first()).toContainText("68.0°F");

  // Two days of Tilt log, falling from 1.050; the forecast appears once it is in.
  const rows = Array.from({ length: 48 }, (_, i) => {
    const at = new Date(Date.now() - (48 - i) * 3_600_000);
    return `${at.getMonth() + 1}/${at.getDate()}/${at.getFullYear()} ${at.toTimeString().slice(0, 8)},${(1.05 - i * 0.0004).toFixed(3)},68,RED,Test,`;
  });
  await page.locator('input[type="file"]').setInputFiles({
    name: "tilt.csv", mimeType: "text/csv", buffer: Buffer.from(["Timepoint,SG,Temp,Color,Beer,Comment", ...rows].join("\n")),
  });
  await expect(page.getByText("Added 48 readings.")).toBeVisible();
  await expect(page.locator(".ferment-chart svg")).toBeVisible();
  await page.getByRole("button", { name: "Remove 48 imported readings" }).click();
  await expect(log).toHaveCount(1);

  await page.getByRole("textbox", { name: "Final gravity" }).fill("1.012");
  await page.getByRole("button", { name: "Fermentation is done" }).click();
  await expect(page.getByText("Fermenter 7 is ready to package.")).toBeVisible();
  await page.goto("/fermentation");
  await expect(page.getByRole("table", { name: "Ready to package" })).toContainText(name);
});
