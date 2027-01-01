import { describe, expect, it } from "vitest";

import { adjustFromSearch, amountChanges, applyAmounts, mainRest, type Press } from "./recipeAdjust";
import type { EditLine } from "./recipeEdit";

const line = (key: string, amount: string, unit: EditLine["display_unit"]): EditLine => ({
  key, ingredient_id: key, unit: "g", display_unit: unit, amount, use_stage: "MASH", timing_minutes: "", alpha: "", whirlpool_temperature_c: null,
});

describe("recipe adjust", () => {
  it("fills new amounts on the right rows, rounded to what you can weigh", () => {
    const { lines, before } = applyAmounts([line("malt", "28", "lb"), line("empty", "", "oz"), line("hop", "2", "oz")], ["malt", "hop"], ["13000", null]);
    expect(lines.map((l) => l.amount)).toEqual(["28.66", "", "2"]);
    expect(before).toEqual({ malt: "28" });
  });

  it("shows the change from before the first press", () => {
    const press = (amounts: Record<string, string>): Press => ({ metric: "og", direction: "up", explanation: "", amounts, attenuation: "76" });
    expect(amountChanges([press({ malt: "28" }), press({ malt: "28.5" })], [line("malt", "29", "lb"), line("hop", "2", "oz")])).toEqual([
      { key: "malt", before: "28", after: "29", unit: "lb" },
    ]);
  });

  it("finds the saccharification rest, not the mash out or protein rest", () => {
    const steps = [{ name: "Protein", temp: "122", minutes: "90" }, { name: "Sacch", temp: "152", minutes: "60" }, { name: "Out", temp: "168", minutes: "10" }];
    expect(mainRest(steps, false)).toBe(1);
    expect(mainRest([], false)).toBe(-1);
  });

  it("reads the link from the recipe page", () => {
    expect(adjustFromSearch("?adjust=ibu:down")).toEqual({ metric: "ibu", direction: "down" });
    expect(adjustFromSearch("?adjust=ph:up")).toBeNull();
    expect(adjustFromSearch("")).toBeNull();
  });
});
