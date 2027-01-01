import { expect, test } from "@playwright/test";

import { csrfHeaders, postJson, signIn } from "./helpers";

test("plus and minus change the amounts, and undo puts them back", async ({ page }) => {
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
    name: `Buttons ${stamp}`, equipment_profile_id: equipment.id, batch_size_liters: "38", style_name: "Double IPA",
    ingredients: [
      { ingredient_id: malt.id, amount: "13000", unit: "g", use_stage: "MASH" },
      { ingredient_id: hop.id, amount: "90", unit: "g", use_stage: "BOIL", timing_minutes: 60 },
    ],
  });
  await page.goto(`/recipes/${recipe.version_id}`);
  await page.getByRole("link", { name: "Raise OG by 0.002" }).click();
  const changed = page.getByRole("region", { name: "What the buttons changed" });
  await expect(changed).toContainText("All grain up");
  const malts = page.getByLabel(`Malt ${stamp} amount`);
  await expect(malts).not.toHaveValue("28.66");
  await changed.getByRole("button", { name: "Undo" }).click();
  await expect(malts).toHaveValue("28.66");
  await expect(changed).toBeHidden();
  await page.getByRole("button", { name: "Raise SRM by 0.5" }).click();
  await expect(page.getByText("There is no color malt to adjust")).toBeVisible();
});
