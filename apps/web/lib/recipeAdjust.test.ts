import { describe, expect, it } from "vitest";

import { addStep, amountChanges, applyAmounts, changeNotes, editHref, mainRest, outsideStyle, sliderSpan, stepsFromSearch, type Step } from "./recipeAdjust";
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

  it("shows the change from before the first move", () => {
    const lines = [line("malt", "29", "lb"), line("hop", "2", "oz")];
    expect(amountChanges([{ malt: "28" }, { malt: "28.5" }], lines)).toEqual([{ line: lines[0], before: "28" }]);
  });

  it("finds the saccharification rest, not the mash out or protein rest", () => {
    const steps = [{ name: "Protein", temp: "122", minutes: "90" }, { name: "Sacch", temp: "152", minutes: "60" }, { name: "Out", temp: "168", minutes: "10" }];
    expect(mainRest(steps, false)).toBe(1);
    expect(mainRest([], false)).toBe(-1);
  });

  it("reaches half a range past the style, and always to the recipe's own number", () => {
    expect(sliderSpan("og", 1.07, ["1.060", "1.080"])).toEqual({ min: 1.05, max: 1.09, step: 0.001, band: { left: expect.closeTo(25), width: expect.closeTo(50) } });
    expect(sliderSpan("ibu", 120, ["25", "60"])).toMatchObject({ min: 7, max: 120 });
    expect(sliderSpan("fg", 1.02, null as never)).toEqual({ min: 1.014, max: 1.026, step: 0.001, band: undefined });
    expect(sliderSpan("ibu", 0, ["5", "15"])).toMatchObject({ min: 1, max: 20 });
  });

  it("knows when fitting would change something", () => {
    const ranges: Record<string, [string, string]> = { og: ["1.060", "1.080"], ibu: ["25", "60"] };
    expect(outsideStyle({ og: "1.070", ibu_estimate: "63" }, ranges)).toBe(true);
    expect(outsideStyle({ og: "1.070", ibu_estimate: "50" }, ranges)).toBe(false);
    expect(outsideStyle(null, ranges)).toBe(false);
  });

  it("carries the moves to the editor in the link", () => {
    const first: Step = { metric: "og", value: "1.070" };
    const second: Step = { metric: "fit", style: "Hazy IPA" };
    const steps = addStep(addStep([first], { metric: "og", value: "1.075" }), second);
    expect(steps).toEqual([{ metric: "og", value: "1.075" }, second]);
    const href = editHref("v1", "Hazy IPA", steps);
    expect(stepsFromSearch(href.slice(href.indexOf("?")))).toEqual(steps);
    expect(editHref("v1", "", [])).toBe("/recipes/v1/edit");
    expect(stepsFromSearch("?steps=oops")).toEqual([]);
  });

  it("says what a move did", () => {
    const changes = [{ metric: "abv" as const, before: "8.21", after: "7.9", explanation: "All grain down 4%" }];
    expect(changeNotes({ changes, problems: ["FG is still outside"] }, "sg")).toEqual(["ABV 8.2% to 7.9%. All grain down 4%.", "FG is still outside."]);
  });
});
