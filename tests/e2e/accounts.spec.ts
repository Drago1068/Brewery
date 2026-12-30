import { expect, test, type Page } from "@playwright/test";

import { createLegacyRecipe, signIn } from "./helpers";

const stamp = Date.now().toString(36);
const production = `Production ${stamp}`;
const guest = `guest-${stamp}`;

async function openBrewery(page: Page, name: string) {
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/auth/brewery") && r.ok()),
    page.getByLabel("Open brewery").selectOption({ label: name }),
  ]);
  await expect(page.getByLabel("Open brewery").locator("option:checked")).toHaveText(name);
  await expect(page).toHaveURL(/\/$/);
}

test("a second brewery starts empty, and a guest sees only that one", async ({ page, browser }) => {
  await signIn(page);
  const recipe = `Home Ale ${stamp}`;
  await createLegacyRecipe(page, recipe);
  await page.goto("/settings");
  await page.getByLabel("Brewery name").fill(`Home ${stamp}`);
  await page.getByRole("button", { name: "Save", exact: true }).click();
  const breweries = page.getByRole("list", { name: "Breweries" });
  await expect(breweries).toContainText(`Home ${stamp}`);

  await page.getByRole("button", { name: "+ New brewery" }).click();
  await page.getByLabel("Name of the new brewery").fill(production);
  await page.getByRole("button", { name: "Add brewery" }).click();
  await expect(breweries).toContainText(production);

  await page.getByRole("button", { name: "+ New person" }).click();
  await page.getByLabel("Profile name").last().fill("Guest Brewer");
  await page.getByLabel("Sign-in name").fill(guest);
  await page.getByLabel(/^First password/).fill("guest-password-1");
  await page.getByRole("group", { name: "Breweries for the new person" }).getByLabel(production).check();
  await page.getByRole("button", { name: "Add person" }).click();
  await expect(page.getByRole("list", { name: "People" })).toContainText("Guest Brewer");

  // A page left open on the home brewery can't save once another one is open.
  const stale = await page.context().newPage();
  await stale.goto("/settings");
  await expect(stale.getByLabel("Brewery name")).toHaveValue(`Home ${stamp}`);

  await openBrewery(page, production);
  await expect(page.getByText(recipe)).toHaveCount(0);
  await stale.getByLabel("Brewery name").fill("Wrong place");
  await stale.getByRole("button", { name: "Save", exact: true }).click();
  await expect(stale.getByText(/Another brewery was opened/).first()).toBeVisible();
  await stale.close();

  const other = await browser.newContext();
  const phone = await other.newPage();
  await phone.goto("/login");
  await phone.getByLabel("Username").fill(guest);
  await phone.getByLabel("Password").fill("guest-password-1");
  await phone.getByRole("button", { name: "Sign in" }).click();
  await expect(phone.getByRole("link", { name: `${production} home` })).toBeVisible();
  await expect(phone.getByLabel("Open brewery")).toHaveCount(0);
  await phone.goto("/settings");
  await expect(phone.getByRole("heading", { name: "Profile" })).toBeVisible();
  await expect(phone.getByRole("heading", { name: "Breweries and people" })).toHaveCount(0);
  await expect(phone.getByLabel("Brewery name")).toHaveCount(0);
  await expect(phone.getByText("Brewery logo")).toHaveCount(0);

  await phone.getByRole("button", { name: "Change sign-in name or password" }).click();
  await phone.getByLabel("Sign-in name").fill(`${guest}-2`);
  await phone.getByLabel("Current password").fill("guest-password-1");
  await phone.getByRole("button", { name: "Save sign-in" }).click();
  await expect(phone.getByText(`${guest}-2`)).toBeVisible();
  await other.close();

  await openBrewery(page, `Home ${stamp}`);
  await expect(page.getByText(recipe).first()).toBeVisible();

  // Leave the shared test account as other specs expect it: one brewery with the default name.
  await page.goto("/settings");
  await page.getByRole("group", { name: /^Breweries for/ }).first().getByLabel(production).click();
  await expect(page.getByLabel("Open brewery").getByText(production)).toHaveCount(0);
  await page.getByLabel("Brewery name").fill("");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("link", { name: "Brewing Platform home" })).toBeVisible();
});
