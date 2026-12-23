import { describe, expect, it } from "vitest";

import { guide, infusionLiters, type GuideContext } from "./brewGuide";
import { fToC } from "./process";
import { US_UNITS } from "./brewday";

const context: GuideContext = {
  target: null,
  units: US_UNITS,
  grainKg: 10,
  strikeLiters: 30,
  preboilLiters: 46,
  postboilLiters: 40,
  fermenterLiters: 38,
  boilOffPerMinute: 0.1,
  entries: {},
  targets: {},
};
const at = (target: number, more: Partial<GuideContext> = {}) => ({ ...context, ...more, target });

describe("brew-day guidance", () => {
  it("says nothing without a target and is quiet inside the tolerance", () => {
    expect(guide("mash_ph", 5.4, context)).toBeNull();
    const ok = guide("mash_ph", 5.4, at(5.3));
    expect(ok?.status).toBe("ok");
    expect(ok?.fixes).toEqual([]);
  });

  it("grades how far off a reading is", () => {
    expect(guide("mash_temperature_c", fToC(149), at(fToC(152)))?.status).toBe("warn");
    expect(guide("mash_temperature_c", fToC(146), at(fToC(152)))?.status).toBe("off");
  });

  it("works out the hot water for a cool mash", () => {
    // (68 - 65) x (0.41 x 10 + 30) / (100 - 68)
    expect(infusionLiters(10, 30, 65, 68, 100)).toBeCloseTo(3.197, 3);
    const cool = guide("mash_temperature_c", 65, at(68));
    expect(cool?.summary).toMatch(/below the 154/);
    expect(cool?.fixes.join(" ")).toContain("3.4 qt of boiling water");
  });

  it("does not suggest an infusion that would swamp the mash", () => {
    const cold = guide("mash_temperature_c", 50, at(68));
    expect(cold?.fixes.join(" ")).toContain("too far for hot water alone");
  });

  it("doses acid and baking soda from the grain weight", () => {
    // 35 mEq/kg/pH x 10 kg x 0.3 = 105 mEq
    expect(guide("mash_ph", 5.6, at(5.3))?.fixes.join(" ")).toContain("about 9 mL of 88% lactic acid");
    expect(guide("mash_ph", 5.0, at(5.3))?.fixes.join(" ")).toContain("about 9 g of baking soda");
  });

  it("offers extra boiling only when it is short, else malt extract", () => {
    const near = guide("preboil_gravity", 1.046, at(1.05))?.fixes.join(" ");
    expect(near).toContain("37 min more");
    const far = guide("preboil_gravity", 1.04, at(1.05))?.fixes.join(" ");
    expect(far).not.toContain("min more");
    expect(far).toContain("To reach the target, stir in 2.6 lb of dry malt extract");
  });

  it("tells diluted wort from poor extraction", () => {
    const diluted = guide("og", 1.05, at(1.06, { entries: { fermenter_volume_liters: "44" }, targets: { fermenter_volume_liters: 38 } }));
    expect(diluted?.reasons[0]).toContain("diluted");
    expect(guide("og", 1.05, at(1.06))?.reasons[0]).toContain("Less sugar");
  });

  it("covers every reading in both directions with reasons and actions", () => {
    const keys = ["strike_temperature_c", "rest_temperature", "mash_temperature_c", "mash_ph", "preboil_gravity", "og", "fg", "preboil_volume_liters", "postboil_volume_liters", "fermenter_volume_liters", "pitch_temperature_c", "ferment_temperature"] as const;
    for (const key of keys) {
      const target = key.includes("temperature") ? 20 : key === "mash_ph" ? 5.3 : key.endsWith("_liters") ? 40 : 1.05;
      const step = key.includes("temperature") ? 5 : key === "mash_ph" ? 0.5 : key.endsWith("_liters") ? 10 : 0.02;
      for (const actual of [target - step, target + step]) {
        const result = guide(key, actual, at(target));
        expect(result?.status, key).toBe("off");
        expect(result?.reasons.length, key).toBeGreaterThan(0);
        expect(result?.fixes.length, key).toBeGreaterThan(0);
      }
    }
  });
});
