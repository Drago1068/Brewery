import { describe, expect, it } from "vitest";

import type { Ingredient } from "./designer";
import { fromDisplay, toDisplay, toEditLines, toPayloadLines, versionLabel, volumeToLiters, lineChanges, type EditLine } from "./recipeEdit";

const catalog: Ingredient[] = [
  { id: "malt", name: "2-Row", category: "FERMENTABLE", canonical_unit: "g" },
  { id: "hop", name: "Citra", category: "HOP", canonical_unit: "g" },
];

describe("recipe edit helpers", () => {
  it("edits grain in lb and hops in oz, and converts back to grams", () => {
    const lines = toEditLines(
      [
        { ingredient_id: "malt", amount: "4535.9237", unit: "g", use_stage: "MASH", timing_minutes: null, hop_alpha_acid_percent: null, whirlpool_temperature_c: null },
        { ingredient_id: "hop", amount: "56.69904625", unit: "g", use_stage: "BOIL", timing_minutes: 60, hop_alpha_acid_percent: "12.500", whirlpool_temperature_c: null },
      ],
      catalog,
    );
    expect(lines.map((l) => `${l.amount} ${l.display_unit}`)).toEqual(["10 lb", "2 oz"]);
    expect(lines[1].alpha).toBe("12.5");
    expect(fromDisplay("10", "lb")).toBe("4535.9237");
    expect(toDisplay("3.785411784", "gal")).toBe("1");
  });

  it("edits in kg, g and L when units are metric", () => {
    const [malt] = toEditLines(
      [{ ingredient_id: "malt", amount: "4500", unit: "g", use_stage: "MASH", timing_minutes: null, hop_alpha_acid_percent: null, whirlpool_temperature_c: null }],
      catalog,
      "metric",
    );
    expect(`${malt.amount} ${malt.display_unit}`).toBe("4.5 kg");
    expect(fromDisplay("4.5", "kg")).toBe("4500.0000");
    expect(volumeToLiters("10", "us")).toBe("37.854");
    expect(volumeToLiters("40", "metric")).toBe("40.000");
  });

  it("names the row with a bad amount or missing boil time", () => {
    const [malt, hop] = toEditLines(
      [
        { ingredient_id: "malt", amount: "1000", unit: "g", use_stage: "MASH", timing_minutes: null, hop_alpha_acid_percent: null, whirlpool_temperature_c: null },
        { ingredient_id: "hop", amount: "28", unit: "g", use_stage: "BOIL", timing_minutes: 60, hop_alpha_acid_percent: null, whirlpool_temperature_c: null },
      ],
      catalog,
    );
    expect(toPayloadLines([{ ...malt, amount: "0" }], catalog).error).toMatch(/^2-Row/);
    expect(toPayloadLines([{ ...hop, timing_minutes: "" }], catalog).error).toMatch(/^Citra: boil/);
    expect(toPayloadLines([malt, hop], catalog).lines).toHaveLength(2);
  });

  it("labels versions with date, brewed flag and change note", () => {
    expect(versionLabel({ version_id: "x", version_number: 3, created_at: "2026-12-17T10:00:00Z", change_note: "More Citra", brewed: true }))
      .toBe("v3 · 2026-12-17 · brewed · More Citra");
  });
});

describe("lineChanges", () => {
  const line = (key: string, change: Partial<EditLine> = {}): EditLine => ({
    key, ingredient_id: key, unit: "g", display_unit: "oz", amount: "2", use_stage: "BOIL", timing_minutes: "60", alpha: "", whirlpool_temperature_c: null, ...change,
  });
  const describeLines = (before: EditLine[], after: EditLine[]) => lineChanges(before, after, (id) => id, (stage) => stage);

  it("names amounts, timing, additions and removals", () => {
    const after = [line("Citra", { amount: "3" }), line("Mosaic", { use_stage: "WHIRLPOOL", timing_minutes: "20" }), line("Simcoe", { amount: "1", timing_minutes: "5" })];
    expect(describeLines([line("Citra"), line("Mosaic"), line("Chinook")], after)).toEqual([
      "Citra 2 to 3 oz", "Mosaic boil 60 min to whirlpool 20 min", "Simcoe 1 oz added", "Chinook removed",
    ]);
  });

  it("finds nothing when nothing changed", () => {
    expect(describeLines([line("Citra")], [line("Citra")])).toEqual([]);
  });
});
