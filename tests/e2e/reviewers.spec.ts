import { expect, test } from "@playwright/test";

import { createLegacyRecipe, signIn } from "./helpers";

const stamp = Date.now().toString(36);

test("a reviewer comments on a recipe, can't change it, and the brewer ticks it off", async ({ page, browser }) => {
  await signIn(page);
  const recipe = await createLegacyRecipe(page, `Reviewed Ale ${stamp}`);
  await page.goto("/settings");
  await page.getByRole("button", { name: "+ New person" }).click();
  await page.getByLabel("Profile name").last().fill(`Pat ${stamp}`);
  await page.getByLabel("Sign-in name").fill(`pat-${stamp}`);
  await page.getByLabel(/^First password/).fill("reviewer-password-1");
  await page.getByRole("group", { name: "Breweries for the new person" }).getByRole("checkbox").first().check();
  await page.getByLabel(/^Review only: can look/).check();
  await page.getByRole("button", { name: "Add person" }).click();
  const person = page.getByRole("list", { name: "People" }).getByRole("listitem").filter({ hasText: `Pat ${stamp}` });
  await expect(person.getByLabel("Review only")).toBeChecked();

  const other = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const phone = await other.newPage();
  await phone.goto("/login");
  await phone.getByLabel("Username").fill(`pat-${stamp}`);
  await phone.getByLabel("Password").fill("reviewer-password-1");
  await phone.getByRole("button", { name: "Sign in" }).click();
  await expect(phone.getByText("Review only", { exact: true })).toBeVisible();
  await phone.goto("/settings");
  await phone.getByRole("textbox", { name: "Profile name" }).fill("Someone else");
  await expect(phone.getByLabel("Brewery name")).toHaveCount(0);
  await phone.getByRole("button", { name: "Save profile name" }).click();
  await expect(phone.getByText(/Your sign-in is for reviewing/).first()).toBeVisible();

  await phone.goto(`/recipes/${recipe.version_id}`);
  await expect(phone.getByRole("heading", { level: 1 })).toContainText(`Reviewed Ale ${stamp}`);
  await phone.getByRole("button", { name: /^Comments on this page/ }).click();
  await phone.getByLabel("What do you think?").fill(`Less crystal malt ${stamp}`);
  await phone.getByRole("button", { name: "Add comment" }).click();
  const panel = phone.getByRole("dialog");
  await expect(panel.getByText(`Less crystal malt ${stamp}`)).toBeVisible();
  await expect(panel.getByRole("button", { name: "Mark done" })).toHaveCount(0);
  await other.close();

  await page.goto("/comments");
  const card = page.locator("section").filter({ hasText: `Reviewed Ale ${stamp}` });
  await card.getByRole("button", { name: "Mark done" }).click();
  await expect(card).toHaveCount(0);
  await page.getByRole("button", { name: /^Show done/ }).click();
  await card.getByRole("link").click();
  await expect(page).toHaveURL(new RegExp(recipe.version_id));
});
