import { describe, expect, it } from "vitest";

import {
  DEFAULT_STARTER,
  cellsNeeded,
  formatTemp,
  kegPsi,
  pitchPlan,
  platoFromSg,
  primingGrams,
  saltAdditions,
  srmToHex,
  starterDme,
  sulfateChloride,
  tempToC,
  viability,
} from "./process";

describe("process calculations", () => {
  it("colors SRM like the standard chart", () => {
    expect(srmToHex(4)).toBe("#FFBF42");
    expect(srmToHex("0.4")).toBe("#FFE699");
    expect(srmToHex(80)).toBe("#36080A");
    expect(srmToHex(null)).toBeNull();
  });

  it("converts temperatures for display and back", () => {
    expect(formatTemp("66.67", "us")).toBe("152°F");
    expect(formatTemp("66.67", "metric", 1)).toBe("66.7°C");
    expect(tempToC("152", "us")).toBe("66.67");
    expect(tempToC("", "us")).toBeNull();
  });

  it("matches the carbonation chart and priming calculators", () => {
    // 2.5 volumes at 38°F is about 11 psi on the usual chart.
    expect(kegPsi(2.5, 38)).toBeGreaterThan(10);
    expect(kegPsi(2.5, 38)).toBeLessThan(12);
    // 5 gal to 2.4 volumes from 68°F needs about 4 oz (115 g) of corn sugar.
    const grams = primingGrams(18.93, 2.4, 68);
    expect(grams).toBeGreaterThan(105);
    expect(grams).toBeLessThan(125);
    expect(primingGrams(18.93, 2.4, 68, "table_sugar")).toBeLessThan(grams);
  });

  it("sizes the pitch and the starter", () => {
    expect(platoFromSg(1.048)).toBeCloseTo(11.9, 1);
    // 5.5 gal of 1.060 ale at 0.75 is about 230 billion cells.
    expect(cellsNeeded(20.8, 1.06, 0.75)).toBeGreaterThan(220);
    expect(cellsNeeded(20.8, 1.06, 0.75)).toBeLessThan(240);
    expect(viability("liquid", "2026-11-18", new Date("2026-12-18T00:00:00"))).toBeCloseTo(0.79, 2);
    expect(starterDme(1, 1.036)).toBeCloseTo(93.75, 1);
    const plan = pitchPlan({ ...DEFAULT_STARTER, package_date: "2026-12-10" }, 20.8, 1.06, new Date("2026-12-18T00:00:00"));
    expect(plan.total).toBeLessThan(plan.needed);
    expect(plan.suggestLiters).not.toBeNull();
    const withStarter = pitchPlan(
      { ...DEFAULT_STARTER, package_date: "2026-12-10", use_starter: true, starter_liters: String(plan.suggestLiters) },
      20.8,
      1.06,
      new Date("2026-12-18T00:00:00"),
    );
    expect(withStarter.total).toBeGreaterThanOrEqual(withStarter.needed);
  });

  it("finds salt additions toward a target profile", () => {
    const { salts, result } = saltAdditions(
      { calcium: 12, magnesium: 0, sodium: 28, sulfate: 11, chloride: 7, bicarbonate: 40 },
      { calcium: 110, sulfate: 250, chloride: 50 },
      40,
    );
    expect(salts.find((s) => s.key === "gypsum")!.grams).toBeGreaterThan(10);
    expect(result.sulfate).toBeGreaterThan(200);
    expect(result.calcium).toBeGreaterThan(80);
    expect(sulfateChloride({ sulfate: 250, chloride: 50 })).toBe(5);
  });
});
