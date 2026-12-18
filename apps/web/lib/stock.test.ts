import { describe, expect, it } from "vitest";

import { formatStock, fromCanonical, inputUnit, shoppingList, toCanonical, visibleRows, type StockRow } from "./stock";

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
});
