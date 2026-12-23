import { describe, expect, it } from "vitest";

import {
  formatPrice,
  formatSpec,
  formatStock,
  fromCanonical,
  historySign,
  inputUnit,
  keySpecs,
  shoppingList,
  specToInput,
  specToStore,
  stockValue,
  toCanonical,
  visibleRows,
  type StockRow,
} from "./stock";

const malt: StockRow = { ingredient_id: "1", name: "Rahr 2-Row", category: "FERMENTABLE", unit: "g", on_hand: "22679.6185" };
const hop: StockRow = { ingredient_id: "2", name: "Citra", category: "HOP", unit: "g", on_hand: "0" };
const yeast: StockRow = { ingredient_id: "3", name: "A38 Juice", category: "YEAST", unit: "each", on_hand: "2" };

describe("stock", () => {
  it("types grain in lb or kg and hops in oz or g", () => {
    expect(inputUnit(malt, "us").label).toBe("lb");
    expect(inputUnit(hop, "us").label).toBe("oz");
    expect(inputUnit(malt, "metric").label).toBe("kg");
    expect(inputUnit(yeast, "us").label).toBe("packs");
    expect(toCanonical("50", malt, "us")).toBe("22679.6185");
    expect(toCanonical("16", hop, "us")).toBe("453.5924");
    expect(fromCanonical(malt.on_hand, malt, "us")).toBe("50");
    expect(() => toCanonical("", hop, "us")).toThrow();
    expect(() => toCanonical("-2", hop, "us")).toThrow();
  });

  it("shows what is on hand, or every match when searching", () => {
    expect(visibleRows([malt, hop, yeast], "").map((r) => r.name)).toEqual(["Rahr 2-Row", "A38 Juice"]);
    expect(visibleRows([malt, hop, yeast], "cit").map((r) => r.name)).toEqual(["Citra"]);
    expect(formatStock(malt.on_hand, malt, "us")).toBe("50.00 lb");
    expect(formatStock(0, hop, "us")).toBe("0 oz");
    expect(formatStock(2, yeast, "us")).toBe("2 packs");
  });

  it("lists only what is short", () => {
    const lines = [
      { ...malt, needed: "9000", short: "0", taken: "0" },
      { ...hop, needed: "113.4", short: "113.4", taken: "0" },
    ];
    expect(shoppingList(lines, "us")).toBe("4.00 oz Citra");
  });

  it("shows specs and prices like BeerSmith", () => {
    const pale = { ...malt, manufacturer: "Rahr", specs: { color_lovibond: "1.8", potential_ppg: "37" }, price_per_unit: "0.0033069" };
    expect(keySpecs(pale)).toBe("1.8 °L · 37 ppg");
    expect(formatPrice(pale.price_per_unit, pale, "us")).toBe("$1.50/lb");
    expect(formatPrice("4.5", yeast, "us")).toBe("$4.50/pack");
    expect(formatPrice(null, yeast, "us")).toBe("");
    expect(keySpecs({ ...hop, specs: { alpha_acid_percent: "12.5", form: "pellet" } })).toBe("12.5% AA · pellet");
    expect(keySpecs({ ...yeast, specs: { product_id: "A38", min_attenuation_percent: "72", max_attenuation_percent: "76", flocculation: "Medium" } })).toBe("A38 · 72-76% att · Medium");
    expect(visibleRows([pale, hop], "rahr").length).toBe(1);
    expect(visibleRows([pale, hop], "", true).length).toBe(2);
    expect(stockValue([pale, { ...yeast, price_per_unit: "4.5" }])).toBeCloseTo(75 + 9, 1);
  });

  it("shows temperatures in °F and stores °C", () => {
    expect(formatSpec("min_temperature_c", "18", "us")).toBe("64 °F");
    expect(formatSpec("min_temperature_c", "18", "metric")).toBe("18 °C");
    expect(specToInput("max_temperature_c", "20", "us")).toBe("68");
    expect(specToStore("max_temperature_c", "68 °F", "us")).toBe("20");
    expect(specToStore("alpha_acid_percent", " 12.5% ", "us")).toBe("12.5");
    expect(specToStore("origin", "", "us")).toBeNull();
    expect(historySign({ kind: "CONSUMPTION", quantity: "100" })).toBe(-100);
    expect(historySign({ kind: "ADJUSTMENT", quantity: "-5" })).toBe(-5);
  });
});

describe("low stock and BeerSmith import", () => {
  it("lists low items, emptiest first", async () => {
    const { lowStock } = await import("./stock");
    const row = (name: string, on_hand: string, reorder_at: string | null, low: boolean) => ({ ingredient_id: name, name, category: "HOP", unit: "g" as const, on_hand, reorder_at, low });
    expect(lowStock([row("a", "90", "100", true), row("b", "10", "100", true), row("c", "500", "100", false)]).map((r) => r.name)).toEqual(["b", "a"]);
  });

  it("summarises an import", async () => {
    const { beerSmithSummary } = await import("./stock");
    expect(beerSmithSummary({ files: ["Grain.bsmx", "Hops.bsmx"], ingredients_created: 1, ingredients_described: 0, opening_lots: 2, inventory_updated: 5, inventory_value: "0", warnings: [] }))
      .toBe("Read Grain, Hops · 5 amounts updated from BeerSmith · 2 new in stock · 1 new ingredient.");
  });
});
