import { describe, expect, it } from "vitest";

import { formatAmount, ingredientRows, sortFindings, type DesignLine, type Finding } from "./recipe";

describe("recipe page helpers", () => {
  it("puts problems before passes", () => {
    const findings: Finding[] = [
      { check: "og", status: "ok", message: "a" },
      { check: "yeast", status: "missing", message: "b" },
      { check: "ibu", status: "high", message: "c" },
    ];
    expect(sortFindings(findings).map((f) => f.check)).toEqual(["ibu", "yeast", "og"]);
  });

  it("shows grain in pounds and hops in ounces", () => {
    expect(formatAmount("4535.9237", "g")).toBe("10.00 lb");
    expect(formatAmount("28.349523125", "g")).toBe("1.00 oz");
    expect(formatAmount("3.785411784", "L")).toBe("1.00 gal");
    expect(formatAmount("0.0049289", "L")).toBe("1.0 tsp");
    expect(formatAmount("4500", "g", "metric")).toBe("4.50 kg");
    expect(formatAmount("28", "g", "metric")).toBe("28 g");
    expect(formatAmount("0.0591471", "L")).toBe("2.0 fl oz");
  });

  it("names lines and orders grains, hops, yeast", () => {
    const line = (id: string, stage: string, extra: Partial<DesignLine> = {}): DesignLine => ({
      ingredient_id: id, amount: "100", unit: "g", use_stage: stage, timing_minutes: null,
      hop_alpha_acid_percent: null, whirlpool_temperature_c: null, ...extra,
    });
    const rows = ingredientRows(
      [line("y", "FERMENTATION"), line("h", "WHIRLPOOL", { timing_minutes: 20, whirlpool_temperature_c: "80", hop_alpha_acid_percent: "14.5" }), line("m", "MASH")],
      [
        { id: "y", name: "Yeast", category: "YEAST" },
        { id: "h", name: "Citra", category: "HOP" },
        { id: "m", name: "Pale Malt", category: "FERMENTABLE" },
      ] as never,
    );
    expect(rows.map((r) => r.name)).toEqual(["Pale Malt", "Citra", "Yeast"]);
    expect(rows[1].use).toBe("Whirlpool · 20 min · 176°F · 14.5% AA");
  });
});
