import { describe, expect, it } from "vitest";

import { compareRows, type BatchResult } from "./compare";

const base: BatchResult = {
  batch_id: "a", label: "B1", version_id: "v1", version_number: 1, brew_date: "2026-11-01",
  og: "1.0520", fg: "1.0110", attenuation_percent: "78.8", abv_percent: "5.38", fermenter_volume_liters: "41.000",
  efficiency_percent: "66.2", mash_temperature_c: "66.7", mash_ph: null, pitch_temperature_c: null,
  max_temperature_c: "20.5", days_to_final_gravity: 4.5, rating: 5, best_score: 41, target_match: 4,
  off_flavors: [], review: null,
};

describe("best-batch compare rows", () => {
  it("formats both sides, marks differences and drops rows empty on both", () => {
    const other = { ...base, label: "B2", version_number: 2, og: "1.0460", rating: 3, off_flavors: ["diacetyl"], max_temperature_c: "22.2" };
    const rows = compareRows(base, other, "sg", "us");
    const byLabel = Object.fromEntries(rows.map((r) => [r.label, r]));
    expect(byLabel["Mash pH"]).toBeUndefined();
    expect(byLabel["OG"]).toMatchObject({ mine: "1.052", other: "1.046", differs: true });
    expect(byLabel["Rating"]).toMatchObject({ mine: "★★★★★", other: "★★★☆☆", differs: true });
    expect(byLabel["Ferment peak (Tilt)"]).toMatchObject({ mine: "69°F", other: "72°F" });
    expect(byLabel["FG"].differs).toBe(false);
    expect(byLabel["Off-flavors"].other).not.toBe("–");
  });
});
