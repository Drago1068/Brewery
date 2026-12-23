import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

test("brewery name and logo from Settings replace the app name and survives a fresh device", async ({ page, browser }) => {
  await signIn(page);
  await page.goto("/settings");
  await page.getByLabel("Brewery name").fill("Test Kettle Works");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("link", { name: "Test Kettle Works home" })).toBeVisible();
  await expect(page).toHaveTitle("Test Kettle Works");

  await page.getByLabel(/^Choose logo/).setInputFiles({
    name: "logo.svg",
    mimeType: "image/svg+xml",
    buffer: Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="600" height="300"><rect width="600" height="300" fill="#a33"/></svg>'),
  });
  await expect(page.getByAltText("Your brewery logo")).toBeVisible();

  const other = await browser.newContext();
  const phone = await other.newPage();
  await signIn(phone);
  await expect(phone.getByRole("link", { name: "Test Kettle Works home" })).toBeVisible();
  const logo = phone.locator(".site-header .brand-logo");
  await expect.poll(() => logo.evaluate((img: HTMLImageElement) => [img.naturalWidth, img.naturalHeight])).toEqual([256, 128]);
  await other.close();

  await page.getByRole("button", { name: "Remove logo" }).click();
  await expect(page.locator(".site-header .brand-mark")).toHaveText("TK");

  await page.getByLabel("Brewery name").fill("");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("link", { name: "Brewing Platform home" })).toBeVisible();
});
