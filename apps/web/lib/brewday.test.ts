import { describe, expect, it } from "vitest";

import { clock, nextStep, secondsLeft, secondsUntilAddition, showReading, toApiValue, type BrewReading, type BrewStep } from "./brewday";

const step = (over: Partial<BrewStep>): BrewStep => ({
  key: "k", section: "Mash", title: "t", detail: "", items: [], minutes: null, at_minutes_left: null,
  reading: null, started_at: null, done_at: null, ...over,
});
const reading = (unit: BrewReading["unit"]): BrewReading => ({ key: "r", label: "Reading", unit, planned: null, value: null });

describe("brew-day units", () => {
  it("converts what the brewer types into API units", () => {
    expect(toApiValue("152", reading("C"), "sg")).toBe("66.67");
    expect(toApiValue("6", reading("L"), "sg")).toBe("22.712");
    expect(toApiValue("1.062", reading("SG"), "sg")).toBe("1.0620");
    expect(Number(toApiValue("15", reading("SG"), "plato"))).toBeCloseTo(1.061, 3);
    expect(toApiValue("5.3", reading("pH"), "sg")).toBe("5.30");
    expect(() => toApiValue("", reading("pH"), "sg")).toThrow("Enter a number");
    expect(() => toApiValue("abc", reading("C"), "sg")).toThrow("must be a number");
  });

  it("shows stored readings in US units", () => {
    expect(showReading("66.6667", "C", "sg")).toBe("152°F");
    expect(showReading("22.712", "L", "sg")).toBe("6.0 gal");
    expect(showReading("1.062", "SG", "sg")).toBe("1.062");
    expect(showReading(null, "SG", "sg")).toBe("-");
  });
});

describe("brew-day timers", () => {
  const start = "2026-12-17T10:00:00Z";
  const t0 = Date.parse(start);

  it("counts a hold down from when it started", () => {
    const mash = step({ minutes: 60, started_at: start });
    expect(secondsLeft(mash, t0 + 10 * 60_000)).toBe(50 * 60);
    expect(secondsLeft({ ...mash, done_at: start }, t0)).toBeNull();
    expect(secondsLeft(step({ minutes: 60 }), t0)).toBeNull();
  });

  it("times boil additions from the boil start", () => {
    const boil = step({ key: "boil", minutes: 60, started_at: start });
    const hop15 = step({ at_minutes_left: 15 });
    expect(secondsUntilAddition(hop15, boil, t0)).toBe(45 * 60);
    expect(secondsUntilAddition(hop15, { ...boil, started_at: null }, t0)).toBeNull();
  });

  it("formats clocks and finds the next step", () => {
    expect(clock(125)).toBe("2:05");
    expect(clock(-5)).toBe("-0:05");
    const steps = [step({ key: "a", done_at: "x" }), step({ key: "b" }), step({ key: "c", section: "Later" })];
    expect(nextStep(steps)?.key).toBe("b");
  });
});
