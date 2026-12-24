import { describe, expect, it } from "vitest";

import { EMPTY_CHANGE, blindText, canSplit, changePayload, checkText, lineLabel, nextStep, type ListedExperiment, type Side } from "./experiments";
import type { QaPanelListed } from "./qa";
import type { DesignLine } from "./recipe";

const dryHop: DesignLine = { ingredient_id: "citra", amount: "113.3981", unit: "g", use_stage: "DRY_HOP", timing_minutes: null, hop_alpha_acid_percent: null, whirlpool_temperature_c: null };
const boil: DesignLine = { ...dryHop, use_stage: "BOIL", timing_minutes: 60 };
const categories = new Map([["citra", "HOP"]]);

function batch(change: Partial<NonNullable<Side["batch"]>> = {}): Side["batch"] {
  return { id: "x", label: "X", stage: "brewing", started: false, brew_date: null, packaged_on: null, fermenter: null, ...change };
}
function experiment(a: Side["batch"], b: Side["batch"], extra: Partial<ListedExperiment> & { panels?: QaPanelListed[] } = {}) {
  return {
    id: "e", title: "T", expectation: null, change: { kind: "ingredient_amount", text: "More" }, design: "separate", planned_tasters: 12, created_at: "", recipe_id: "r", recipe_name: "R", status: "planned",
    control: { version_id: "1", version_number: 1, batch: a }, variant: { version_id: "2", version_number: 2, batch: b },
    blind: { tasters: 0, correct: 0, needed: null, control: 0, variant: 0, none: 0, chance_percent: 0, result: "waiting", panel_ids: [] },
    decision: null, conclusion: null, decided_on: null, ...extra,
  } as ListedExperiment & { panels?: QaPanelListed[] };
}

describe("the change", () => {
  it("sends the new amount in stored units and points at the exact line", () => {
    const { change } = changePayload({ ...EMPTY_CHANGE, line: "1", amount: "8" }, [boil, dryHop], categories, "us");
    expect(change).toEqual({ kind: "ingredient_amount", line: { ingredient_id: "citra", use_stage: "DRY_HOP", timing_minutes: null, amount: "113.3981" }, amount: "226.7962" });
  });
  it("converts temperatures from the unit shown", () => {
    const draft = { ...EMPTY_CHANGE, kind: "mash_temperature" as const, temperature: "148" };
    expect(changePayload(draft, [], categories, "us").change).toEqual({ kind: "mash_temperature", step: 1, temperature_c: "64.44" });
    expect(changePayload({ ...draft, temperature: "64" }, [], categories, "us", "metric").change?.temperature_c).toBe("64.00");
  });
  it("names what is missing", () => {
    expect(changePayload(EMPTY_CHANGE, [dryHop], categories, "us").error).toBe("Pick the ingredient to change.");
    expect(changePayload({ ...EMPTY_CHANGE, line: "0", amount: "lots" }, [dryHop], categories, "us").error).toMatch(/number above 0/);
    expect(changePayload({ ...EMPTY_CHANGE, kind: "mash_ph", ph: "9" }, [], categories, "us").error).toMatch(/between 4 and 7/);
    expect(changePayload({ ...EMPTY_CHANGE, kind: "process", text: " " }, [], categories, "us").error).toBeTruthy();
  });
  it("describes a line the way the brewer knows it", () => {
    expect(lineLabel(boil, "Citra", "us")).toBe("Citra: 4.00 oz, boil 60 min");
  });
  it("offers a split brew only for changes after the boil", () => {
    expect(canSplit("ingredient_amount", dryHop)).toBe(true);
    expect(canSplit("ingredient_amount", boil)).toBe(false);
    expect(canSplit("ingredient_amount")).toBe(false);
    expect(canSplit("fermentation_temperature")).toBe(true);
    expect(canSplit("mash_temperature")).toBe(false);
  });
});

describe("next step", () => {
  const packaged = batch({ stage: "packaged", started: true, packaged_on: "2026-12-20" });
  it("walks from brewing A to the blind tasting", () => {
    expect(nextStep(experiment(batch({ id: "a" }), batch({ id: "b" })))).toMatchObject({ text: "Brew the original (A).", href: "/batches/a/brew-day" });
    expect(nextStep(experiment(packaged, batch({ id: "b" }))).href).toBe("/batches/b/brew-day");
    const waiting = nextStep(experiment(packaged, batch({ id: "b", stage: "fermenting", started: true })));
    expect(waiting.text).toContain("B isn't packaged yet");
    expect(nextStep(experiment(packaged, packaged)).action).toBe("triangle");
  });
  it("sends a split brew to B only to pitch", () => {
    const step = nextStep(experiment(batch({ id: "a", stage: "fermenting", started: true }), batch({ id: "b", started: true }), { design: "split" }));
    expect(step).toMatchObject({ text: "Finish the brew day for B: pitch the yeast.", href: "/batches/b/brew-day" });
  });
  it("goes back to an open tasting, and asks for a batch when one was cancelled", () => {
    const panels = [{ id: "p", status: "open" } as QaPanelListed];
    expect(nextStep(experiment(packaged, packaged, { panels })).href).toBe("/qa/p");
    expect(nextStep(experiment(packaged, null)).text).toContain("The changed beer has no batch");
  });
});

describe("results in words", () => {
  it("shows fair test values in the brewer's units", () => {
    expect(checkText({ key: "mash_temperature_c", status: "warn", control: "67", variant: "66.8" }, "sg", "us").text).toBe("A 152.6°F, B 152.2°F. Further apart than the change explains");
    expect(checkText({ key: "og", status: "ok", control: "1.0500", variant: "1.0510" }, "sg", "us").text).toBe("A 1.050, B 1.051");
    expect(checkText({ key: "changes", status: "warn", control: null, variant: null, count: 3 }, "sg", "us").text).toContain("3 things changed");
    expect(checkText({ key: "mash_ph", status: "missing", control: "5.4", variant: null }, "sg", "us").text).toBe("Not recorded for both");
  });
  it("says how many were needed", () => {
    const blind = experiment(null, null).blind;
    expect(blindText(blind)).toBe("");
    expect(blindText({ ...blind, tasters: 12, correct: 9, needed: 8, result: "different" })).toBe("9 of 12 found the odd cup (8 needed)");
  });
});
