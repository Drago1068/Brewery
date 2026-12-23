import { describe, expect, it } from "vitest";

import type { Ingredient } from "@/lib/designer";
import { findSalt, formatRange, ingredientSpec, previewLines, rangeMark, searchIngredients, yeastAttenuation } from "./recipeDesign";
import type { EditLine } from "@/lib/recipeEdit";

const malt: Ingredient = { id: "m", name: "Caramel/Crystal Malt - 60L", category: "FERMENTABLE", canonical_unit: "g", attributes: { color_lovibond: "60", potential_ppg: "34.2" } };
const pils: Ingredient = { id: "p", name: "Pilsner (Weyermann)", category: "FERMENTABLE", canonical_unit: "g", manufacturer: "Weyermann", attributes: { color_lovibond: "1.7", potential_ppg: "37" } };
const hop: Ingredient = { id: "h", name: "Citra", category: "HOP", canonical_unit: "g", attributes: { alpha_acid_percent: "12.5", form: "pellet", origin: "U.S." } };
const yeast: Ingredient = { id: "y", name: "Kölsch Yeast", category: "YEAST", canonical_unit: "each", manufacturer: "Wyeast", attributes: { min_attenuation_percent: "73", max_attenuation_percent: "77" } };

describe("ingredient specs", () => {
  it("shows BeerSmith's key numbers per category", () => {
    expect(ingredientSpec(malt)).toBe("60 °L · 34.2 PPG");
    expect(ingredientSpec(hop)).toBe("12.5% AA · pellet · U.S.");
    expect(ingredientSpec(yeast)).toBe("75% att.");
    expect(ingredientSpec({ ...yeast, attributes: {} })).toBe("");
  });
  it("uses the average yeast attenuation", () => {
    expect(yeastAttenuation(yeast)).toBeCloseTo(0.75);
    expect(yeastAttenuation(malt)).toBeUndefined();
  });
});

describe("ingredient search", () => {
  const catalog = [malt, pils, hop, yeast];
  it("filters by tab and matches every word, accents folded", () => {
    expect(searchIngredients(catalog, "", "FERMENTABLE").map((i) => i.id)).toEqual(["m", "p"]);
    expect(searchIngredients(catalog, "weyer pils", "FERMENTABLE").map((i) => i.id)).toEqual(["p"]);
    expect(searchIngredients(catalog, "kolsch", "YEAST").map((i) => i.id)).toEqual(["y"]);
    expect(searchIngredients(catalog, "citra", "FERMENTABLE")).toEqual([]);
  });
  it("puts names that start with the query first", () => {
    const crystal: Ingredient = { ...malt, id: "c", name: "Crystal 40" };
    expect(searchIngredients([malt, crystal], "crystal", "FERMENTABLE").map((i) => i.id)).toEqual(["c", "m"]);
  });
});

describe("style range bars", () => {
  it("marks low, inside and high", () => {
    expect(rangeMark(1.05, ["1.045", "1.060"]).status).toBe("ok");
    expect(rangeMark(1.04, ["1.045", "1.060"]).status).toBe("low");
    expect(rangeMark(70, ["30", "50"]).status).toBe("high");
    expect(rangeMark(70, ["30", "50"]).marker).toBe(100);
    const mark = rangeMark(40, ["30", "50"]);
    expect(mark.left).toBe(25);
    expect(mark.width).toBe(50);
    expect(mark.marker).toBe(50);
    expect(rangeMark(undefined, ["1", "2"]).status).toBe("none");
    expect(rangeMark(5, [null, "2"]).status).toBe("none");
  });
  it("formats ranges", () => {
    expect(formatRange("og", ["1.044", "1.054"])).toBe("1.044–1.054");
    expect(formatRange("ibu", ["25", "45"])).toBe("25–45");
    expect(formatRange("ibu", [null, null])).toBe("");
  });
});

describe("preview lines", () => {
  const line = (over: Partial<EditLine>): EditLine => ({
    key: "k", ingredient_id: "m", unit: "g", display_unit: "lb", amount: "10", use_stage: "MASH", timing_minutes: "", alpha: "", whirlpool_temperature_c: null, ...over,
  });
  it("skips unfinished rows and keeps the row keys", () => {
    const result = previewLines([line({ key: "a" }), line({ key: "b", amount: "" }), line({ key: "c", ingredient_id: "h", display_unit: "oz", amount: "2", use_stage: "BOIL", timing_minutes: "x", alpha: "13" })]);
    expect(result.keys).toEqual(["a", "c"]);
    expect(result.ingredients[0]).toMatchObject({ amount: "4535.9237", timing_minutes: null });
    expect(result.ingredients[1]).toMatchObject({ timing_minutes: 0, hop_alpha_acid_percent: "13.000" });
  });
});

describe("water salts in the library", () => {
  const salt = (id: string, name: string, unit: Ingredient["canonical_unit"] = "g"): Ingredient => ({ id, name, category: "WATER_ADDITION", canonical_unit: unit });
  const library = [salt("g", "Gypsum (Calcium Sulfate)"), salt("e", "Epsom Salt (MgSO4)"), salt("c", "Calcium Chloride", "L"), salt("n", "Canning Salt")];
  it("matches by name and weighed unit", () => {
    expect(findSalt(library, "gypsum")?.id).toBe("g");
    expect(findSalt(library, "epsom")?.id).toBe("e");
    expect(findSalt(library, "nacl")?.id).toBe("n");
    expect(findSalt(library, "cacl2")).toBeUndefined();
  });
});
