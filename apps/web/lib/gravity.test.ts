import { describe, expect, it } from "vitest";

import { formatGravity, loadGravityUnit, saveGravityUnit, sgToPlato } from "./gravity";

describe("gravity units", () => {
  it("converts specific gravity to Plato like BeerSmith", () => {
    // BeerSmith showed 17.533 °P for a 1.0721 recipe and 14.526 °P for 1.0591.
    expect(sgToPlato(1.0721)).toBeCloseTo(17.53, 1);
    expect(sgToPlato(1.0591)).toBeCloseTo(14.53, 1);
    expect(sgToPlato(1.0)).toBeCloseTo(0, 1);
  });

  it("formats in the chosen unit", () => {
    expect(formatGravity("1.0721", "sg")).toBe("1.072");
    expect(formatGravity("1.0721", "plato")).toBe("17.5 °P");
    expect(formatGravity(undefined, "plato")).toBe("Not calculated");
    expect(formatGravity("abc", "sg")).toBe("Not calculated");
  });

  it("remembers the choice and defaults to specific gravity", () => {
    const store = new Map<string, string>();
    const storage = {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => void store.set(key, value),
    };
    expect(loadGravityUnit(storage)).toBe("sg");
    saveGravityUnit(storage, "plato");
    expect(loadGravityUnit(storage)).toBe("plato");
    expect(loadGravityUnit(undefined)).toBe("sg");
  });
});
