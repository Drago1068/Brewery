import { describe, expect, it } from "vitest";

import { abv, brixToSg, dilution, hydrometerCorrection, num, refractometerFg } from "./tools";

describe("brewing tools", () => {
  it("converts Brix to SG like BeerSmith", () => {
    expect(brixToSg(12.5, 1)).toBeCloseTo(1.0504, 3);
    expect(brixToSg(13, 1.04)).toBeCloseTo(1.0504, 3);
  });
  it("estimates FG from refractometer readings (Terrill)", () => {
    // 13 °Bx before, 6.5 °Bx after, WCF 1.04: about 1.010
    expect(refractometerFg(13, 6.5)).toBeCloseTo(1.010, 2);
  });
  it("corrects hydrometer readings for temperature", () => {
    expect(hydrometerCorrection(1.050, 60)).toBeCloseTo(1.050, 4);
    expect(hydrometerCorrection(1.050, 100)).toBeCloseTo(1.0563, 3);
  });
  it("gives ABV and apparent attenuation", () => {
    const result = abv(1.050, 1.010);
    expect(result.simple).toBeCloseTo(5.25, 2);
    expect(result.alternate).toBeCloseTo(5.36, 1);
    expect(result.attenuation).toBeCloseTo(80, 5);
  });
  it("works out top-up water and boil-off", () => {
    expect(dilution(10, 1.060, 1.050).change).toBeCloseTo(2, 5);
    expect(dilution(12, 1.050, 1.060).change).toBeCloseTo(-2, 5);
  });
  it("reads typed numbers", () => {
    expect(num("1,050")).toBe(1.05);
    expect(num(" ")).toBeUndefined();
    expect(num("abc")).toBeUndefined();
  });
});
