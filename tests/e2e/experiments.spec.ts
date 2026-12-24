import { expect, test } from "@playwright/test";

import { createLegacyRecipe, signIn } from "./helpers";

test("experiment: plan, brew once for two fermenters, taste blind, decide", async ({ page }) => {
  const name = `Experiment ${Date.now()}`;
  await signIn(page);
  await createLegacyRecipe(page, name);
  await page.goto("/experiments");
  await page.getByRole("link", { name: "Plan an experiment" }).click();
  const recipe = page.getByLabel("Which recipe?");
  const option = recipe.locator("option", { hasText: name });
  await recipe.selectOption(await option.getAttribute("value"));
  await page.getByLabel("What will you change?").selectOption("process");
  await page.getByLabel("What will you do differently?").fill("Closed transfer");
  await expect(page.getByRole("radio", { name: /One brew day/ })).toBeChecked();
  await page.getByLabel("Tasters you can get").fill("6");
  await expect(page.getByText("5 of 6 must find the odd cup.")).toBeVisible();
  await page.getByRole("button", { name: "Set up both batches" }).click();

  await expect(page.getByRole("heading", { name: "Closed transfer" })).toBeVisible({ timeout: 20_000 });
  const plan = page.url();
  // Brew A; B gets the brew day and only needs its own yeast.
  await page.getByRole("link", { name: "Open brew day" }).click();
  await expect(page.getByText("One brew day, two fermenters.")).toBeVisible();
  const ids: string[] = [];
  for (const side of ["A · as is", "B · changed"]) {
    await page.goto(plan);
    const href = await page.getByRole("region", { name: side }).getByRole("link", { name: "Open batch" }).getAttribute("href");
    ids.push(href!.split("/").pop()!);
  }
  const patch = (id: string, path: string, body: unknown) =>
    page.evaluate(async ([url, data]) => {
      const response = await fetch(url, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": sessionStorage.getItem("csrf_token") ?? "" },
        body: data,
      });
      return response.status;
    }, [`/api/v1/lab/batches/${id}${path}`, JSON.stringify(body)]);
  expect(await patch(ids[0], "/brew-day", { done: { "mash-in": new Date().toISOString(), pitch: new Date().toISOString() }, entries: { og: "1.050" } })).toBe(200);
  await page.goto(plan);
  await expect(page.getByText("Finish the brew day for B: pitch the yeast.")).toBeVisible();
  for (const id of ids) expect(await patch(id, "", { fg: "1.010", packaged_on: "2026-12-20" })).toBe(200);

  await page.goto(plan);
  await page.getByRole("button", { name: "Start blind tasting" }).click();
  // The page a taster holds doesn't say what was changed.
  await expect(page.getByRole("heading", { name: "Triangle test" })).toBeVisible({ timeout: 20_000 });
  for (let taster = 1; taster <= 6; taster++) {
    await page.getByLabel("Taster name").fill(`Taster ${taster}`);
    await page.locator(".chip.cup").first().click();
    await page.getByRole("button", { name: "No favorite" }).click();
    await page.getByRole("button", { name: "Save answer" }).click();
    await expect(page.getByText(`Saved Taster ${taster}'s answer.`)).toBeVisible();
  }
  await page.goto(plan);
  await expect(page.getByText("The result stays hidden until you close the tasting.")).toBeVisible();
  await page.getByRole("link", { name: "Continue tasting" }).click();
  await page.getByRole("button", { name: "Close panel" }).click();
  // The first cup is the odd one at 2 of the 6 seats, so this is exactly what luck gives.
  await expect(page.getByText("2 of 6 picked the odd cup (needed 5)")).toBeVisible();

  await page.goto(plan);
  await expect(page.getByRole("heading", { name: "Not settled" })).toBeVisible();
  await page.getByRole("radio", { name: "Keep the original" }).click();
  await page.getByLabel("What did you learn?").fill("Too few tasters");
  await page.getByRole("button", { name: "Save decision" }).click();
  await expect(page.getByRole("heading", { name: "Decision: Keep the original" })).toBeVisible();
  await page.goto("/experiments");
  await expect(page.getByRole("list", { name: "Finished experiments" })).toContainText("Too few tasters");
});
