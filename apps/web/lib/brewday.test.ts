import { describe, expect, it } from "vitest";

import {
  addMinutes,
  additionCountdowns,
  alarms,
  applyChange,
  currentTab,
  entryLabel,
  entryText,
  extraSteps,
  formatClock,
  formatItem,
  mergeChanges,
  NO_PROGRESS,
  parseEntry,
  pauseTimer,
  resumeTimer,
  secondsLeft,
  startTimer,
  timerLeft,
  type Progress,
  type Step,
  type Units,
  US_UNITS,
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
const empty: Progress = NO_PROGRESS;
const PLATO: Units = { gravity: "plato", volumes: "us", temps: "us" };
const METRIC: Units = { gravity: "sg", volumes: "metric", temps: "metric" };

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
    expect(progress).toEqual({ ...empty, entries: { og: "1.050" } });
  });

  it("reads US units and gravity in either unit", () => {
    expect(parseEntry("fermenter_volume_liters", "10.5", US_UNITS)).toBe("39.747");
    expect(parseEntry("mash_temperature_c", "152", US_UNITS)).toBe("66.67");
    expect(parseEntry("og", "1.062", US_UNITS)).toBe("1.0620");
    expect(Number(parseEntry("og", "15", PLATO))).toBeCloseTo(1.061, 3);
    expect(parseEntry("mash_ph", "", US_UNITS)).toBeNull();
    expect(() => parseEntry("mash_ph", "abc", US_UNITS)).toThrow();
    expect(entryText("fermenter_volume_liters", "39.747", US_UNITS)).toBe("10.50");
    expect(entryText("og", "1.0620", PLATO)).toBe("15.2");
  });

  it("takes gravity in either scale and follows the unit switches", () => {
    expect(Number(parseEntry("og", "14.9", US_UNITS))).toBeCloseTo(1.061, 3);
    expect(parseEntry("og", "1.062", PLATO)).toBe("1.0620");
    expect(parseEntry("mash_temperature_c", "66.7", METRIC)).toBe("66.7");
    expect(parseEntry("preboil_volume_liters", "45,5", METRIC)).toBe("45.500");
    expect(entryLabel("mash_temperature_c", US_UNITS)).toBe("Mash temp (°F)");
    expect(entryLabel("mash_temperature_c", METRIC)).toBe("Mash temp (°C)");
  });

  it("holds a paused timer still and picks up where it stopped", () => {
    let progress = applyChange(empty, startTimer("mash-rest-0", t(0)));
    progress = applyChange(progress, pauseTimer("mash-rest-0", t(20)));
    expect(timerLeft(steps[0], progress, t(50))).toBe(40 * 60);
    expect(alarms(steps, progress, t(90))).toEqual([]);
    progress = applyChange(progress, resumeTimer("mash-rest-0", progress, t(50)));
    expect(progress.paused).toEqual({});
    expect(timerLeft(steps[0], progress, t(60))).toBe(30 * 60);
    progress = applyChange(progress, addMinutes("mash-rest-0", progress, 5));
    expect(timerLeft(steps[0], progress, t(60))).toBe(35 * 60);
  });

  it("holds hop additions while the boil is paused", () => {
    let progress = applyChange(empty, startTimer("boil-start", t(0)));
    progress = applyChange(progress, pauseTimer("boil-start", t(5)));
    expect(additionCountdowns(steps, progress, t(30))["boil-add-1"]).toBe(45 * 60);
  });

  it("rings for added timers and opens on the step to do next", () => {
    const progress = applyChange(empty, { extra: { x1: { name: "Vorlauf", minutes: 10 } }, ...startTimer("x1", t(0)) });
    expect(alarms(extraSteps(progress), progress, t(11))).toEqual(["x1"]);
    expect(currentTab(steps, progress)).toBe("mash");
    expect(currentTab(steps, applyChange(progress, { done: { "mash-rest-0": START } }))).toBe("boil");
  });

  it("shows salts in grams and small liquids in mL", () => {
    const acid = { name: "Lactic Acid", category: "WATER_ADDITION", amount: "0.01", unit: "L", use_stage: "MASH", minutes: null, whirlpool_temperature_c: null };
    expect(formatItem(acid)).toBe("10 mL Lactic Acid");
    expect(formatItem({ ...acid, name: "Gypsum", amount: "6.5", unit: "g" })).toBe("6.5 g Gypsum");
  });

  it("formats amounts in US units", () => {
    const hop = { name: "Citra", category: "HOP", amount: "113.4", unit: "g", use_stage: "WHIRLPOOL", minutes: 20, whirlpool_temperature_c: "77.78" };
    expect(formatItem(hop)).toBe("4.00 oz Citra at 172°F, 20 min");
    expect(formatItem({ ...hop, use_stage: "DRY_HOP", minutes: 4320, whirlpool_temperature_c: null })).toBe("4.00 oz Citra, 3 days");
    expect(formatItem({ ...hop, name: "Pale", amount: "9071.85", use_stage: "MASH" })).toBe("20.00 lb Pale");
  });
});
