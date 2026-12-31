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

test("a brewer signs off an apprentice's skill, and the apprentice sees it", async ({ page, browser }) => {
  await signIn(page);
  await page.goto("/settings");
  await page.getByRole("button", { name: "+ New person" }).click();
  await page.getByLabel("Profile name").last().fill(`Alex ${stamp}`);
  await page.getByLabel("Sign-in name").fill(`alex-${stamp}`);
  await page.getByLabel(/^First password/).fill("apprentice-password-1");
  await page.getByRole("group", { name: "Breweries for the new person" }).getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Add person" }).click();
  await expect(page.getByRole("list", { name: "People" }).getByText(`Alex ${stamp}`)).toBeVisible();

  await page.goto("/learn/skills");
  await page.getByLabel("Whose skills").selectOption({ label: `Alex ${stamp}` });
  const mashIn = page.locator(".skill-list>li").filter({ hasText: "Dough in and hit the mash temperature" });
  await mashIn.locator("summary").click();
  await mashIn.getByRole("button", { name: "Sign off" }).click();
  await mashIn.getByLabel("Note (optional)").fill("Hit 152 first time");
  await mashIn.getByRole("button", { name: `I saw Alex ${stamp} do this` }).click();
  await expect(mashIn).toContainText("✓ Signed off");
  await expect(page.getByText(`Alex ${stamp} has 1 of`)).toBeVisible();

  const other = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const phone = await other.newPage();
  await phone.goto("/login");
  await phone.getByLabel("Username").fill(`alex-${stamp}`);
  await phone.getByLabel("Password").fill("apprentice-password-1");
  await phone.getByRole("button", { name: "Sign in" }).click();
  await expect(phone.getByRole("table", { name: "Recipes" })).toBeVisible();
  await phone.goto("/learn/skills");
  const mine = phone.locator(".skill-list>li").filter({ hasText: "Dough in and hit the mash temperature" });
  await mine.locator("summary").click();
  await expect(mine).toContainText("Hit 152 first time");
  await expect(phone.getByRole("button", { name: /Sign off|Withdraw/ })).toHaveCount(0);
  await other.close();

  await mashIn.getByRole("button", { name: "Withdraw" }).click();
  await mashIn.getByRole("button", { name: "Withdraw this sign-off" }).click();
  await expect(mashIn).toContainText("Not yet");
});
