import { describe, expect, it } from "vitest";

import { applyDraft, type DraftChange, type ProcessPart } from "./diagnosis";
import type { EditLine } from "./recipeEdit";

const line = (key: string, ingredient_id: string, use_stage: string, timing: string, amount: string, unit: EditLine["display_unit"]): EditLine => ({
  key, ingredient_id, unit: "g", display_unit: unit, amount, use_stage, timing_minutes: timing, alpha: "", whirlpool_temperature_c: null,
});
const lines = [line("a", "malt", "MASH", "", "10", "lb"), line("b", "hop", "BOIL", "60", "1", "oz"), line("c", "hop", "WHIRLPOOL", "20", "4", "oz")];
const process: ProcessPart = {
  mashPh: "5.4",
  mash: [{ name: "Sacch", temp: "152", minutes: "" }],
  fermentation: { profile: "Ale", steps: [{ name: "Primary", days: "10", temp: "66", end: "" }] },
};
const base = { why: "x", confidence: "medium" as const, applies: true };

describe("applying an AI draft to the edit form", () => {
  it("changes the right lines and steps and marks what changed", () => {
    const draft: DraftChange[] = [
      { ...base, kind: "ingredient_amount", change: "Malt 11 lb", ingredient_id: "malt", use_stage: "MASH", timing_minutes: null, amount: "4989.5161" },
      { ...base, kind: "ingredient_time", change: "Hop at 45", ingredient_id: "hop", use_stage: "BOIL", timing_minutes: 60, minutes: 45 },
      { ...base, kind: "mash_temperature", change: "Mash 150 F", step: 1, temperature_c: "65.56" },
      { ...base, kind: "fermentation_temperature", change: "Ferment 64 F", step: 1, temperature_c: "17.78" },
      { ...base, kind: "mash_ph", change: "pH 5.3", ph: "5.30" },
      { ...base, kind: "other", change: "Pitch at 64 F", applies: false, problem: "by hand" },
    ];
    const result = applyDraft(lines, process, draft, "us");
    expect(result.lines.map((l) => `${l.amount} ${l.timing_minutes}`)).toEqual(["11 ", "1 45", "4 20"]);
    expect(result.changedKeys).toEqual(["a", "b"]);
    expect(result.process?.mash[0]).toEqual({ name: "Sacch", temp: "150", minutes: "60" });
    expect(result.process?.fermentation?.steps[0].temp).toBe("64");
    expect(result.process?.mashPh).toBe("5.3");
    expect(result.dirty.sort()).toEqual(["fermentation", "mash", "mashPh"]);
    expect(result.byHand.map((c) => c.change)).toEqual(["Pitch at 64 F"]);
    expect(lines[0].amount).toBe("10"); // the input is not changed
    expect(process.mash[0].temp).toBe("152");
  });

  it("removes a line and leaves a change it can't place for doing by hand", () => {
    const result = applyDraft(lines, process, [
      { ...base, kind: "remove_ingredient", change: "Drop whirlpool hop", ingredient_id: "hop", use_stage: "WHIRLPOOL", timing_minutes: 20 },
      { ...base, kind: "ingredient_amount", change: "Gone line", ingredient_id: "nope", use_stage: "MASH", timing_minutes: null, amount: "1" },
    ], "us");
    expect(result.lines.map((l) => l.key)).toEqual(["a", "b"]);
    expect(result.byHand.map((c) => c.change)).toEqual(["Gone line"]);
  });
});
