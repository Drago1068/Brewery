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

test("a recipe can be judged as another style, and the review answers questions", async ({ page }) => {
  await signIn(page);
  const recipe = await createLegacyRecipe(page, `What if ${Date.now()}`);
  const review = {
    id: "11111111-1111-4111-8111-111111111111", created_at: new Date().toISOString(), model: "fake",
    what_if_style: "Hazy IPA", messages: [],
    review: { summary: "Too bitter for a hazy.", strengths: [], suggestions: [], watch_for: [], style_change: ["Haze is now wanted"] },
  };
  // No AI key in the test setup, so the two AI answers are played back.
  await page.route("**/ai-reviews", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    expect(route.request().postDataJSON()).toEqual({ what_if_style: "Hazy IPA" });
    await route.fulfill({ status: 201, json: review });
  });
  await page.route("**/ai-reviews/*/messages", (route) =>
    route.fulfill({ status: 201, json: { id: "m1", created_at: review.created_at, model: "fake", question: route.request().postDataJSON().question, answer: { answer: "Softer, more juicy.", suggestions: [] } } }));
  await page.goto(`/recipes/${recipe.version_id}`);
  await page.getByRole("button", { name: "AI review", exact: true }).click();
  await expect(page.getByText("This recipe has no BJCP style to compare with")).toBeVisible();
  await page.getByLabel("Judge it as").selectOption("Hazy IPA");
  await page.getByRole("button", { name: "Review as Hazy IPA" }).click();
  await expect(page.getByText("Haze is now wanted")).toBeVisible();
  await page.getByLabel("Your question").fill("What if I use Citra?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("Softer, more juicy.")).toBeVisible();
  await expect(page.getByLabel("Your question")).toHaveValue("");
  await page.getByRole("link", { name: "Edit the recipe as Hazy IPA" }).click();
  await expect(page.getByLabel("Style", { exact: false }).first()).toHaveValue("Hazy IPA");
});
