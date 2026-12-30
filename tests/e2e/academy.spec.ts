import { expect, test } from "@playwright/test";

import { createLegacyRecipe, signIn } from "./helpers";

const stamp = Date.now().toString(36);

test("a lesson of your own is read, checked and counted", async ({ page }) => {
  await signIn(page);
  await page.goto("/learn/write");
  const title = `Krush in the whirlpool ${stamp}`;
  await page.getByLabel("Title").fill(title);
  await page.getByRole("combobox", { name: "Module" }).selectOption({ label: "Hops" });
  await page.getByLabel("Lesson", { exact: true }).fill("Two batches so far.\n\n- **Peach** first\n- Low bite");
  await page.getByLabel("Question", { exact: true }).fill("Which aroma came first?");
  await page.getByLabel("Answer 1", { exact: true }).fill("Pine");
  await page.getByLabel("Answer 2", { exact: true }).fill("Peach");
  await page.getByLabel("Answer 2 is right").check();
  await page.getByLabel("Why it is right").fill("Both batches smelled of peach.");
  await page.getByRole("button", { name: "Save lesson" }).click();

  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.locator(".lesson-text strong")).toHaveText("Peach");
  await page.getByRole("button", { name: "Start the check" }).click();
  await page.getByRole("button", { name: "Check my answers" }).click();
  await expect(page.locator(".academy-test").getByRole("alert")).toContainText("1 question still open");
  await page.getByRole("radio", { name: "Peach" }).check();
  // An interrupted test is still there after a reload.
  await page.reload();
  await page.getByRole("button", { name: "Start the check" }).click();
  await expect(page.getByRole("radio", { name: "Peach" })).toBeChecked();
  await page.getByRole("button", { name: "Check my answers" }).click();
  await expect(page.getByRole("heading", { name: "Lesson learned: 1 of 1 right" })).toBeVisible();

  await page.goto("/learn");
  await page.getByLabel("Find a lesson").fill(stamp);
  await expect(page.locator(".module-card li")).toContainText("✓ Done");

  // Starting over clears the progress and keeps the lesson.
  await page.getByRole("button", { name: "Reset my progress" }).click();
  await page.getByRole("button", { name: "Keep my progress" }).click();
  await expect(page.locator(".module-card li")).toContainText("✓ Done");
  await page.getByRole("button", { name: "Reset my progress" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Reset my progress" }).click();
  await expect(page.getByRole("button", { name: "Reset my progress" })).toHaveCount(0);
  await expect(page.locator(".module-card li")).toContainText(title);
  await expect(page.locator(".module-card li")).not.toContainText("Done");
});

test("a module test explains every missed answer", async ({ page }) => {
  await signIn(page);
  await page.goto("/learn/test/module/water");
  const unknown = page.getByRole("radio", { name: "I don't know" });
  await expect(unknown).toHaveCount(10);
  for (let i = 0; i < 10; i++) await unknown.nth(i).check();
  await page.getByRole("button", { name: "Check my answers" }).click();
  await expect(page.getByRole("heading", { name: "Not passed yet: 0 of 10 right" })).toBeVisible();
  await expect(page.locator(".right-answer")).toHaveCount(10);
  await page.getByRole("link", { name: /^Read: / }).first().click();
  await expect(page.getByRole("heading", { name: "Check what you know" })).toBeVisible();
});

test("a recipe suggests lessons that fit it", async ({ page }) => {
  await signIn(page);
  const recipe = await createLegacyRecipe(page, `Academy Ale ${stamp}`);
  await page.goto(`/recipes/${recipe.version_id}`);
  const card = page.locator(".learn-card");
  await card.locator("summary").click();
  await expect(card.getByRole("link").first()).toBeVisible();
  await card.getByRole("link").first().click();
  await expect(page).toHaveURL(/\/learn\/lesson\//);
});
