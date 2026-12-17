import { describe, expect, it } from "vitest";

import { sgToPlato } from "./gravity";
import {
  chartPoints,
  draftTotal,
  emptyTasting,
  formatDescriptors,
  measuredResults,
  offFlavorLabel,
  parseDescriptors,
  parseGravity,
  platoToSg,
  pvaDisplay,
  readingTrend,
  tastingPayload,
} from "./lab";

describe("lab helpers", () => {
  it("round-trips Plato and SG closely", () => {
    for (const sg of [1.04, 1.065, 1.09]) expect(platoToSg(sgToPlato(sg))).toBeCloseTo(sg, 3);
  });

  it("parses gravity in either unit", () => {
    expect(parseGravity("1.062", "sg", "OG")).toBe("1.0620");
    expect(Number(parseGravity("17.5", "plato", "OG"))).toBeCloseTo(1.0718, 3);
    expect(parseGravity(" ", "sg", "OG")).toBeNull();
    expect(() => parseGravity("62", "sg", "OG")).toThrow("OG should look like 1.050");
  });

  it("works out attenuation and ABV", () => {
    const result = measuredResults("1.060", "1.012")!;
    expect(result.attenuation).toBeCloseTo(80, 1);
    expect(result.abv).toBeCloseTo(6.3, 1);
    expect(measuredResults("1.060", null)).toBeNull();
  });

  it("builds a tasting and checks score ranges", () => {
    const draft = { ...emptyTasting("2026-12-16", "Ivan"), scores: { aroma: "9", flavor: "15" }, off_flavors: ["diacetyl"], comments: { aroma: " citrus ", flavor: "" } };
    expect(draftTotal(draft)).toBe(24);
    expect(tastingPayload(draft)).toEqual({
      source: "self", tasted_on: "2026-12-16", taster: "Ivan", blind: false, off_flavors: ["diacetyl"],
      comments: { aroma: "citrus" }, aroma_score: 9, flavor_score: 15,
    });
    expect(() => tastingPayload({ ...draft, scores: { aroma: "13" } })).toThrow("Aroma is scored 0-12");
    expect(() => tastingPayload({ ...draft, source: "competition" })).toThrow("Name the competition");
  });

  it("labels off-flavors", () => {
    expect(offFlavorLabel("dms")).toBe("DMS");
    expect(offFlavorLabel("sour_acidic")).toBe("Sour / acidic");
    expect(offFlavorLabel("light_struck")).toBe("Light-struck");
  });
});

describe("taste target descriptors", () => {
  it("reads names with optional 0-5 intensity", () => {
    const parsed = parseDescriptors("citrus 4, stone fruit 3,\npine, , bready 0");
    expect(parsed).toEqual([
      { name: "citrus", intensity: 4 },
      { name: "stone fruit", intensity: 3 },
      { name: "pine", intensity: 3 },
      { name: "bready", intensity: 0 },
    ]);
    expect(formatDescriptors(parsed)).toBe("citrus 4, stone fruit 3, pine 3, bready 0");
  });
});

describe("Tilt readings", () => {
  const at = (hours: number, gravity: string | null, temp = "20") => ({
    id: String(hours), taken_at: new Date(Date.UTC(2026, 11, 1) + hours * 3600_000).toISOString(),
    gravity, temperature_c: temp, device: "Tilt RED",
  });

  it("measures the 24 h drop and calls it stable after 48 flat hours", () => {
    const active = readingTrend([at(0, "1.060"), at(12, "1.050"), at(36, "1.030")]);
    expect(active.drop24h).toBeCloseTo(0.02, 4);
    expect(active.stable).toBe(false);
    const done = readingTrend([at(0, "1.013"), at(24, "1.012"), at(48, "1.0125")]);
    expect(done.stable).toBe(true);
    expect(readingTrend([at(0, null)]).drop24h).toBeNull();
  });

  it("scales a series into the chart box", () => {
    expect(chartPoints([at(0, "1.060"), at(10, "1.040")], (r) => Number(r.gravity), 100, 50)).toBe("0.0,0.0 100.0,50.0");
    expect(chartPoints([at(0, "1.060")], (r) => Number(r.gravity), 100, 50)).toBe("");
  });
});

describe("planned vs actual display", () => {
  it("shows gravity in points or Plato, volume in gallons", () => {
    const og = { metric: "og", planned: "1.060", actual: "1.054", difference: "-0.006", status: "warn" as const };
    expect(pvaDisplay(og, "sg")).toEqual({ label: "OG", planned: "1.060", actual: "1.054", difference: "-6.0 pts" });
    expect(pvaDisplay(og, "plato").difference).toBe("-1.4 °P");
    expect(pvaDisplay({ metric: "mash_ph", planned: "5.30", actual: "5.42", difference: "0.12", status: "warn" }, "sg"))
      .toEqual({ label: "Mash pH", planned: "5.30", actual: "5.42", difference: "+0.12" });
    expect(pvaDisplay({ metric: "pre_boil_gravity", planned: "1.054", actual: "1.050", difference: "-0.004", status: "warn" }, "sg").label)
      .toBe("Pre-boil gravity");
    const vol = { metric: "volume_liters", planned: "40", actual: "37.6", difference: "-0.06", status: "warn" as const };
    expect(pvaDisplay(vol, "sg")).toEqual({ label: "Into fermenter", planned: "10.6 gal", actual: "9.9 gal", difference: "-6%" });
    const fg = { metric: "fg", planned: "1.012", actual: null, difference: null, status: "missing" as const };
    expect(pvaDisplay(fg, "sg").actual).toBe("-");
  });
});
