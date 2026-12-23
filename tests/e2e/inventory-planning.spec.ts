import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

test("add an ingredient, buy it with another, and see where it is kept", async ({ page }) => {
  const run = Date.now();
  const hop = `E2E Hop ${run}`;
  const acid = `E2E Acid ${run}`;
  const freezer = `Freezer ${run}`;
  await signIn(page);

  await page.goto("/stock/new");
  await page.getByRole("tab", { name: "Hop", exact: true }).click();
  await page.getByLabel("Name", { exact: true }).fill(hop);
  await page.getByLabel("Alpha acid (%)").fill("12.5");
  await page.getByLabel("Source").fill("Hop Shop");
  await page.getByLabel("Kept in").fill(freezer);
  await page.getByLabel("Amount (oz)").fill("8");
  await page.getByRole("button", { name: "Add ingredient", exact: true }).click();
  await expect(page.getByRole("heading", { name: hop })).toBeVisible();
  await expect(page.locator(".stock-vitals")).toContainText(freezer);

  await page.goto("/stock/purchase");
  await page.getByLabel("Find an ingredient").fill(hop);
  await page.getByRole("button", { name: new RegExp(hop) }).click();
  await page.getByRole("group", { name: hop }).getByLabel("Amount (oz)").fill("4");
  await page.getByRole("group", { name: hop }).getByLabel("Total price ($)").fill("10");

  // Something the library doesn't have yet, without leaving the purchase.
  await page.getByLabel("Find an ingredient").fill(acid);
  await page.getByRole("button", { name: "Not in the list" }).click();
  const form = page.getByRole("form", { name: "Add ingredient" });
  await form.getByRole("tab", { name: "Water salt or acid" }).click();
  await expect(form.getByLabel("Name", { exact: true })).toHaveValue(acid);
  await form.getByLabel("Measured").selectOption("L");
  await form.getByLabel("Strength (%)").fill("88");
  await form.getByRole("button", { name: "Add ingredient", exact: true }).click();
  await page.getByRole("group", { name: acid }).getByLabel("Amount (fl oz)").fill("5");
  await page.getByRole("button", { name: "Add 2 to inventory · $10.00" }).click();

  await expect(page.getByRole("heading", { name: /^Inventory/ })).toBeVisible();
  await page.getByRole("tab", { name: /^Hops/ }).click();
  await page.getByLabel("Storage place").selectOption(freezer);
  const row = page.locator("a.stock-line");
  await expect(row).toHaveCount(1);
  await expect(row).toContainText("12.00 oz");
  await expect(row).toContainText("Hop Shop");
});
