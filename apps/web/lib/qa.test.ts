import { describe, expect, it } from "vitest";

import { nextOpenSeat, offFlavorRows, pourRows, resultTone, type QaSeat } from "./qa";

const seats: QaSeat[] = [
  { seat: 1, cups: [{ code: "101", sample: "A" }, { code: "202", sample: "A" }, { code: "303", sample: "B" }], odd_code: "303", answered: true },
  { seat: 2, cups: [{ code: "404", sample: "A" }, { code: "505", sample: "B" }, { code: "606", sample: "A" }], odd_code: "505" },
];

describe("qa panels", () => {
  it("writes the pour sheet with beer names", () => {
    expect(pourRows(seats, "Batch 12", "Gold")[0]).toEqual({ seat: 1, cups: "101: Batch 12 · 202: Batch 12 · 303: Gold", answered: true });
  });

  it("sends the next taster to the first open seat", () => {
    expect(nextOpenSeat(seats)?.seat).toBe(2);
    expect(nextOpenSeat([seats[0]])).toBeUndefined();
  });

  it("tallies off-flavors with share of tasters", () => {
    const rows = offFlavorRows({ responses: 4, off_flavors: { dms: 1, diacetyl: 2 }, flagged_off_flavors: ["diacetyl"], result: "fail", message: "" });
    expect(rows).toEqual([
      { key: "diacetyl", count: 2, percent: 50, flagged: true },
      { key: "dms", count: 1, percent: 25, flagged: false },
    ]);
  });

  it("colours results", () => {
    expect(resultTone("true_to_brand", "pass")).toBe("ok");
    expect(resultTone("triangle", "different")).toBe("bad");
    expect(resultTone("triangle", "same")).toBe("ok");
    expect(resultTone("triangle", "waiting")).toBe("neutral");
  });
});
