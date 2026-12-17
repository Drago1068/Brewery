import { describe, expect, it } from "vitest";

import {
  additionCountdowns,
  alarms,
  applyChange,
  entryText,
  formatClock,
  formatItem,
  mergeChanges,
  parseEntry,
  secondsLeft,
  type Progress,
  type Step,
} from "./brewday";

const START = "2026-12-19T16:00:00.000Z";
const t = (minutes: number) => Date.parse(START) + minutes * 60_000;
const steps: Step[] = [
  { key: "mash-rest-0", phase: "mash", title: "Mash", timer_minutes: 60 },
  { key: "boil-start", phase: "boil", title: "Start the boil", timer_minutes: 60, is_boil: true },
  { key: "boil-add-0", phase: "boil", title: "Add Magnum", boil_minute: 60 },
  { key: "boil-add-1", phase: "boil", title: "Add Mosaic", boil_minute: 10 },
  { key: "boil-add-2", phase: "boil", title: "Add Whirlfloc", boil_minute: null },
];
const empty: Progress = { done: {}, timers: {}, entries: {} };

describe("brew day", () => {
  it("counts down timers and formats clocks", () => {
    expect(secondsLeft(START, 60, t(15))).toBe(45 * 60);
    expect(formatClock(45 * 60)).toBe("45:00");
    expect(formatClock(3725)).toBe("1:02:05");
    expect(formatClock(-65)).toBe("+1:05");
  });

  it("times boil additions from the boil start", () => {
    expect(additionCountdowns(steps, empty, t(5))).toEqual({});
    const boiling = applyChange(empty, { timers: { "boil-start": START } });
    expect(additionCountdowns(steps, boiling, t(5))).toEqual({ "boil-add-0": -300, "boil-add-1": 45 * 60 });
  });

  it("rings for due additions and finished timers until ticked", () => {
    let progress = applyChange(empty, { timers: { "boil-start": START, "mash-rest-0": START } });
    expect(alarms(steps, progress, t(1))).toEqual(["boil-add-0"]);
    progress = applyChange(progress, { done: { "boil-add-0": START } });
    expect(alarms(steps, progress, t(61))).toEqual(["mash-rest-0", "boil-start", "boil-add-1"]);
  });

  it("merges and clears changes like the API", () => {
    const merged = mergeChanges({ done: { a: START } }, { done: { a: null }, entries: { og: "1.050" } });
    const progress = applyChange({ ...empty, done: { a: START } }, merged);
    expect(progress).toEqual({ done: {}, timers: {}, entries: { og: "1.050" } });
  });

  it("reads US units and gravity in either unit", () => {
    expect(parseEntry("fermenter_volume_liters", "10.5", "sg")).toBe("39.747");
    expect(parseEntry("mash_temperature_c", "152", "sg")).toBe("66.67");
    expect(parseEntry("og", "1.062", "sg")).toBe("1.0620");
    expect(Number(parseEntry("og", "15", "plato"))).toBeCloseTo(1.061, 3);
    expect(parseEntry("mash_ph", "", "sg")).toBeNull();
    expect(() => parseEntry("mash_ph", "abc", "sg")).toThrow();
    expect(entryText("fermenter_volume_liters", "39.747", "sg")).toBe("10.50");
    expect(entryText("og", "1.0620", "plato")).toBe("15.2");
  });

  it("formats amounts in US units", () => {
    const hop = { name: "Citra", category: "HOP", amount: "113.4", unit: "g", use_stage: "WHIRLPOOL", minutes: 20, whirlpool_temperature_c: "77.78" };
    expect(formatItem(hop)).toBe("4.00 oz Citra at 172°F, 20 min");
    expect(formatItem({ ...hop, use_stage: "DRY_HOP", minutes: 4320, whirlpool_temperature_c: null })).toBe("4.00 oz Citra, 3 days");
    expect(formatItem({ ...hop, name: "Pale", amount: "9071.85", use_stage: "MASH" })).toBe("20.00 lb Pale");
  });
});
