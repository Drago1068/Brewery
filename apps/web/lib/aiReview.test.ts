import { describe, expect, it } from "vitest";

import { formatStyleRange, styleRows } from "./aiReview";
import type { Checks } from "./recipe";

const checks = (name: string, ranges: Record<string, [string | null, string | null]>, findings: Checks["findings"]): Checks => ({
  recipe_version_id: "v", style: { name, guide: "BJCP 2021", code: "1A", ranges }, findings,
  summary: { ok: 0, low: 0, high: 0, missing: 0, info: 0 },
});

describe("styleRows", () => {
  const own = checks("Double IPA", { og: ["1.065", "1.085"], ibu: ["60", "100"] }, []);
  const asked = checks("Hazy IPA", { og: ["1.060", "1.085"], ibu: ["25", "60"] }, [
    { check: "og", status: "ok", message: "", value: "1.078" },
    { check: "ibu", status: "high", message: "", value: "85" },
    { check: "yeast", status: "missing", message: "" },
  ]);

  it("puts the numbers beside both styles, judged by the asked one", () => {
    expect(styleRows(own, asked, "sg")).toEqual([
      { key: "og", label: "OG", value: "1.078", own: "1.065-1.085", asked: "1.060-1.085", status: "ok", mark: expect.objectContaining({ status: "ok" }) },
      { key: "ibu", label: "IBU", value: "85", own: "60-100", asked: "25-60", status: "high", mark: expect.objectContaining({ status: "high" }) },
    ]);
  });

  it("reads open-ended or missing ranges as a dash", () => {
    expect(formatStyleRange("ibu", ["60", null], "sg")).toBe("–");
    expect(formatStyleRange("fg", ["1.008", "1.018"], "sg")).toBe("1.008-1.018");
  });

  it("uses Plato when chosen, and a dash when the recipe has no style", () => {
    const row = styleRows({ ...own, style: null }, asked, "plato")[0];
    expect(row).toMatchObject({ value: "18.9 °P", own: "–", asked: "14.7-20.5" });
  });
});
