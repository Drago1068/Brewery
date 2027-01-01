import { expect, test } from "@playwright/test";

import { csrfHeaders, postJson, signIn } from "./helpers";

test("a style changes only the ranges, sliders change the recipe, and Save As keeps or changes the name", async ({ page }) => {
  await signIn(page);
  const headers = await csrfHeaders(page);
  const post = (path: string, data: unknown) => postJson(page.request, `/api/v1${path}`, data, headers);
  const stamp = Date.now();
  const equipment = await post("/equipment-profiles", {
    name: `Adjust ${stamp}`, default_batch_liters: "38", mash_tun_volume_liters: "80", kettle_volume_liters: "90",
    fermenter_volume_liters: "60", brewhouse_efficiency: "0.72", mash_efficiency: "0.78", boil_off_liters_per_hour: "4",
    grain_absorption_liters_per_kg: "1", mash_tun_deadspace_liters: "1", kettle_loss_liters: "1", transfer_loss_liters: "0",
    fermenter_loss_liters: "1", packaging_loss_liters: "0",
  });
  const item = (name: string, category: string, attributes: object, unit = "g") =>
    post("/ingredients", { name: `${name} ${stamp}`, category, canonical_unit: unit, attributes });
  const malt = await item("Malt", "FERMENTABLE", { potential_ppg: "37", color_lovibond: "2" });
  const hop = await item("Hop", "HOP", { alpha_acid_percent: "12" });
  const recipe = await post("/recipe-designs", {
    name: `Sliders ${stamp}`, equipment_profile_id: equipment.id, batch_size_liters: "38", style_name: "Double IPA",
    ingredients: [
      { ingredient_id: malt.id, amount: "13000", unit: "g", use_stage: "MASH" },
      { ingredient_id: hop.id, amount: "90", unit: "g", use_stage: "BOIL", timing_minutes: 60 },
    ],
  });
  await page.goto(`/recipes/${recipe.version_id}`);
  const changed = page.getByRole("region", { name: "What the sliders changed" });
  const ingredients = page.getByRole("region", { name: "Ingredients" });
  const style = page.getByRole("combobox", { name: "Style" });
  const og = page.getByRole("slider", { name: "Set OG" });
  const saveAs = page.getByRole("button", { name: "Save As", exact: true });
  const start = await og.inputValue();

  // Another style: its ranges show, the recipe stays as it is, and there is nothing to save.
  await style.selectOption("Hazy IPA");
  await expect(page.getByText("Green is the BJCP 2021 range for 21C Hazy IPA. Your recipe has not changed")).toBeVisible();
  await expect(og).toHaveValue(start);
  await expect(ingredients).not.toContainText("was");
  await expect(saveAs).toBeHidden();

  // A slider changes the recipe on the page; Undo puts it back.
  await og.press("ArrowRight");
  await og.press("ArrowRight");
  await expect(changed).toContainText("All grain up");
  await expect(ingredients).toContainText("was 28.66 lb");
  await changed.getByRole("button", { name: "Undo" }).click();
  await expect(saveAs).toBeHidden();
  await expect(og).toHaveValue(start);

  // Same name: the next version, in the new style.
  await og.press("ArrowRight");
  await saveAs.click();
  await expect(page.getByLabel("Recipe name")).toHaveValue(`Sliders ${stamp}`);
  await page.getByRole("button", { name: "Save new version" }).click();
  await expect(page.getByRole("combobox", { name: "Recipe version" })).toContainText("v2");
  await expect(style).toHaveValue("Hazy IPA");
  await expect(saveAs).toBeHidden();
  await expect(ingredients).not.toContainText("28.66 lb");

  // Another name: a separate recipe.
  await page.getByRole("slider", { name: "Set IBU" }).press("ArrowLeft");
  await saveAs.click();
  await page.getByLabel("Recipe name").fill(`Renamed ${stamp}`);
  await page.getByRole("button", { name: "Save new recipe" }).click();
  await expect(page.getByRole("heading", { name: `Renamed ${stamp}` })).toBeVisible();
  await expect(page.locator(".version-pill")).toHaveText("v1");

  // Slider changes come along to the editor.
  await page.goto(`/recipes/${recipe.version_id}`);
  await og.press("ArrowLeft");
  await expect(changed).toContainText("All grain down");
  await page.getByRole("link", { name: "Change ingredients" }).click();
  const malts = page.getByLabel(`Malt ${stamp} amount`);
  await expect(changed).toContainText("All grain down");
  await expect(malts).not.toHaveValue("28.66");
  await changed.getByRole("button", { name: "Undo" }).click();
  await expect(malts).toHaveValue("28.66");
  await expect(saveAs).toBeHidden();
  await page.getByRole("slider", { name: "Set SRM" }).press("ArrowRight");
  await expect(page.getByText("There is no color malt to adjust")).toBeVisible();

  // Changing a hop's timing by hand brings up the same Save As, and changing it back hides it.
  const minutes = page.getByLabel(`Hop ${stamp} minutes`);
  await minutes.fill("15");
  await expect(page.getByText(`Hop ${stamp} boil 60 min to boil 15 min`)).toBeVisible();
  await minutes.fill("60");
  await expect(saveAs).toBeHidden();
  await minutes.fill("15");
  await saveAs.click();
  await page.getByLabel("Recipe name").fill(`Late hops ${stamp}`);
  await page.getByRole("button", { name: "Save new recipe" }).click();
  await expect(page.getByRole("heading", { name: `Late hops ${stamp}` })).toBeVisible();
  await expect(ingredients).toContainText("15 min");

  // A new name can also rename the recipe instead.
  await page.getByRole("link", { name: "Edit", exact: true }).click();
  await page.getByLabel(`Hop ${stamp} amount`).fill("4");
  await saveAs.click();
  await page.getByLabel("Recipe name").fill(`Later hops ${stamp}`);
  await page.getByRole("checkbox", { name: /Rename Late hops/ }).check();
  await page.getByRole("button", { name: "Save new version" }).click();
  await expect(page.getByRole("heading", { name: `Later hops ${stamp}` })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Recipe version" })).toContainText("v2");
});
