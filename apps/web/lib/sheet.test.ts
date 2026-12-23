import { describe, expect, it } from "vitest";

import type { Ingredient } from "./designer";
import type { DesignLine } from "./recipe";
import { brewSheetSections } from "./sheet";

const item = (id: string, category: string): Ingredient => ({ id, name: id, category, canonical_unit: "g" });
const catalog = [item("pils", "FERMENTABLE"), item("crystal", "FERMENTABLE"), item("sugar", "FERMENTABLE"), item("magnum", "HOP"), item("citra", "HOP"), item("gypsum", "WATER_ADDITION"), item("us05", "YEAST"), item("whirlfloc", "MISCELLANEOUS")];
const line = (ingredient_id: string, amount: string, use_stage: string, timing_minutes: number | null = null): DesignLine =>
  ({ ingredient_id, amount, unit: "g", use_stage, timing_minutes, hop_alpha_acid_percent: null, whirlpool_temperature_c: null } as unknown as DesignLine);

describe("brew sheet sections", () => {
  const sections = brewSheetSections([
    line("crystal", "500", "MASH"), line("pils", "4500", "MASH"), line("sugar", "500", "BOIL", 15),
    line("citra", "50", "WHIRLPOOL", 20), line("magnum", "20", "BOIL", 60), line("whirlfloc", "1", "BOIL", 15),
    line("citra", "100", "DRY_HOP", 4320), line("gypsum", "5", "MASH"), line("us05", "1", "FERMENTATION"),
  ], catalog);
  it("orders the grist by weight with its share", () => {
    expect(sections.grain.map((l) => [l.ingredient_id, l.percent])).toEqual([["pils", "90.0"], ["crystal", "10.0"]]);
  });
  it("lists hot-side additions in brew-day order", () => {
    expect(sections.boil.map((l) => l.ingredient_id)).toEqual(["magnum", "sugar", "whirlfloc", "citra"]);
  });
  it("keeps salts, yeast and post-boil additions apart", () => {
    expect(sections.water.map((l) => l.ingredient_id)).toEqual(["gypsum"]);
    expect(sections.yeast.map((l) => l.ingredient_id)).toEqual(["us05"]);
    expect(sections.later.map((l) => l.ingredient_id)).toEqual(["citra"]);
  });
});
