import type { BatchResult, Change } from "./compare";
import { formatGravity, type GravityUnit } from "./gravity";
import { formatTemp, tempToC, type Process } from "./process";
import type { QaPanelListed } from "./qa";
import { formatAmount, type DesignLine } from "./recipe";
import { displayUnit, fromDisplay } from "./recipeEdit";
import type { UnitSystem } from "./settings";

/** Planned experiments: a recipe as it is (control) against one change (variant). */

export type ChangeKind =
  | "ingredient_amount"
  | "ingredient_time"
  | "swap_ingredient"
  | "remove_ingredient"
  | "mash_temperature"
  | "mash_ph"
  | "fermentation_temperature"
  | "process"
  | "version";
export type Arm = "control" | "variant";
export type Decision = "use_change" | "keep_original" | "repeat";
export type ExperimentStatus = "planned" | "brewing" | "tasting" | "decided";
export type BlindResult = "waiting" | "too_few" | "different" | "same";

export type Side = {
  version_id: string;
  version_number: number;
  batch: { id: string; label: string; stage: string; started: boolean; brew_date: string | null; packaged_on: string | null; fermenter: string | null } | null;
};
export type Blind = {
  tasters: number;
  correct: number;
  needed: number | null;
  control: number;
  variant: number;
  none: number;
  chance_percent: number;
  result: BlindResult;
  panel_ids: string[];
};
export type ListedExperiment = {
  id: string;
  title: string;
  expectation: string | null;
  change: { kind: ChangeKind; text: string };
  design: "split" | "separate";
  planned_tasters: number;
  created_at: string;
  recipe_id: string;
  recipe_name: string;
  status: ExperimentStatus;
  control: Side;
  variant: Side;
  blind: Blind;
  decision: Decision | null;
  conclusion: string | null;
  decided_on: string | null;
};
export type FairCheck = {
  key: "changes" | "og" | "mash_temperature_c" | "mash_ph" | "pitch_temperature_c" | "max_temperature_c" | "packaged_on";
  status: "ok" | "warn" | "missing";
  control: string | null;
  variant: string | null;
  count?: number;
};
export type ExperimentDetail = ListedExperiment & {
  recipe_changes: Change[];
  fermenter_plan: Record<Arm, string[]> | null;
  results: Record<Arm, BatchResult> | null;
  checks: FairCheck[] | null;
  verdict: { headline: string; text: string; suggestion: Decision | null; caveats: string[] } | null;
  panels: QaPanelListed[];
  newest_version_id: string;
  current: Arm | null;
};

export const CHANGE_KINDS: { key: ChangeKind; label: string }[] = [
  { key: "ingredient_amount", label: "Amount of an ingredient" },
  { key: "swap_ingredient", label: "Swap an ingredient (hop, malt, yeast)" },
  { key: "ingredient_time", label: "When an ingredient goes in" },
  { key: "remove_ingredient", label: "Leave an ingredient out" },
  { key: "mash_temperature", label: "Mash temperature" },
  { key: "mash_ph", label: "Mash pH" },
  { key: "fermentation_temperature", label: "Fermentation temperature" },
  { key: "process", label: "Something not in the recipe" },
  { key: "version", label: "Two versions I already have" },
];
export const LINE_KINDS: ChangeKind[] = ["ingredient_amount", "swap_ingredient", "ingredient_time", "remove_ingredient"];

export const STATUS_LABEL: Record<ExperimentStatus, string> = { planned: "Planned", brewing: "Brewing", tasting: "Tasting", decided: "Decided" };
export const DECISION_LABEL: Record<Decision, string> = { use_change: "Use the change", keep_original: "Keep the original", repeat: "Test it again" };

const STAGE_LABEL: Record<string, string> = {
  MASH: "mash", FIRST_WORT: "first wort", BOIL: "boil", WHIRLPOOL: "whirlpool", DRY_HOP: "dry hop",
  FERMENTATION: "ferment", PACKAGING: "package", MISCELLANEOUS: "other",
};
/** Additions that go in after the wort is divided over the fermenters. */
const FERMENTER_STAGES = ["DRY_HOP", "FERMENTATION", "PACKAGING"];

export function lineLabel(line: DesignLine, name: string, units: UnitSystem): string {
  const time = line.timing_minutes ? ` ${line.timing_minutes} min` : "";
  return `${name}: ${formatAmount(line.amount, line.unit, units)}, ${STAGE_LABEL[line.use_stage] ?? line.use_stage.toLowerCase()}${time}`;
}

/** Whether one brew day can serve both beers. "version" is up to the server, which compares them. */
export function canSplit(kind: ChangeKind, line?: Pick<DesignLine, "use_stage">): boolean {
  if (LINE_KINDS.includes(kind)) return Boolean(line && FERMENTER_STAGES.includes(line.use_stage));
  return kind === "fermentation_temperature" || kind === "process" || kind === "version";
}

export type ChangeDraft = {
  kind: ChangeKind;
  line: string;
  amount: string;
  minutes: string;
  swap: string;
  step: string;
  temperature: string;
  ph: string;
  text: string;
  version: string;
};
export const EMPTY_CHANGE: ChangeDraft = { kind: "ingredient_amount", line: "", amount: "", minutes: "", swap: "", step: "1", temperature: "", ph: "", text: "", version: "" };

/** The change as the API wants it, or the first thing still missing. */
export function changePayload(draft: ChangeDraft, lines: DesignLine[], categories: Map<string, string>, units: UnitSystem, temps: UnitSystem = units): { change?: Record<string, unknown>; error?: string } {
  const { kind } = draft;
  if (LINE_KINDS.includes(kind)) {
    const line = draft.line === "" ? undefined : lines[Number(draft.line)];
    if (!line) return { error: "Pick the ingredient to change." };
    const at = { ingredient_id: line.ingredient_id, use_stage: line.use_stage, timing_minutes: line.timing_minutes, amount: line.amount };
    if (kind === "remove_ingredient") return { change: { kind, line: at } };
    if (kind === "swap_ingredient") return draft.swap ? { change: { kind, line: at, ingredient_id: draft.swap } } : { error: "Pick what to use instead." };
    if (kind === "ingredient_time") {
      const minutes = Number(draft.minutes);
      if (!draft.minutes.trim() || !Number.isInteger(minutes) || minutes < 0) return { error: "The new time must be whole minutes." };
      return { change: { kind, line: at, minutes } };
    }
    const amount = fromDisplay(draft.amount, displayUnit(line.unit, categories.get(line.ingredient_id) ?? "", units));
    return amount ? { change: { kind, line: at, amount } } : { error: "The new amount must be a number above 0." };
  }
  if (kind === "mash_temperature" || kind === "fermentation_temperature") {
    const celsius = draft.temperature.trim() && Number.isFinite(Number(draft.temperature)) ? tempToC(draft.temperature, temps) : null;
    if (!celsius) return { error: "Type the new temperature." };
    return { change: { kind, step: Number(draft.step), temperature_c: Number(celsius).toFixed(2) } };
  }
  if (kind === "mash_ph") {
    const ph = Number(draft.ph);
    if (!draft.ph.trim() || !(ph >= 4 && ph <= 7)) return { error: "Mash pH should be between 4 and 7." };
    return { change: { kind, ph: ph.toFixed(2) } };
  }
  if (kind === "version") return draft.version ? { change: { kind, version_id: draft.version } } : { error: "Pick the version to compare with." };
  if (draft.text.trim().length < 3) return { error: "Say what you will do differently." };
  return { change: { kind, text: draft.text.trim() } };
}

/** What the recipe has now for the step being changed, shown beside the new value. */
export function stepsFor(kind: ChangeKind, process: Process | undefined): { name: string; temperature_c: string | null }[] {
  if (kind === "mash_temperature") return process?.mash.steps ?? [];
  if (kind === "fermentation_temperature") return process?.fermentation?.steps ?? [];
  return [];
}

export type NextStep = { text: string; href?: string; label?: string; action?: "triangle" };

/** The one thing to do next, with where to do it. */
export function nextStep(experiment: ListedExperiment & { panels?: QaPanelListed[] }): NextStep {
  const { control, variant, design, blind } = experiment;
  const a = control.batch;
  const b = variant.batch;
  if (experiment.decision) return { text: "This experiment is finished." };
  if (!a || !b) return { text: `The ${a ? "changed" : "original"} beer has no batch. Set one up below.` };
  if (!a.started) return { text: design === "split" ? "Brew once, then fill two fermenters. Do the brew day on A; it's copied to B." : "Brew the original (A).", href: `/batches/${a.id}/brew-day`, label: "Open brew day" };
  if (design === "separate" && !b.started) return { text: "Brew the changed beer (B). Keep everything else the same as last time.", href: `/batches/${b.id}/brew-day`, label: "Open brew day" };
  const unpitched = [a, b].find((batch) => batch.stage === "brewing");
  if (unpitched) return { text: `Finish the brew day for ${unpitched === a ? "A" : "B"}: pitch the yeast.`, href: `/batches/${unpitched.id}/brew-day`, label: "Open brew day" };
  const open = [a, b].find((batch) => !batch.packaged_on);
  if (open) return { text: `Ferment both the same way, then package them. ${open === a ? "A" : "B"} isn't packaged yet.`, href: `/batches/${open.id}`, label: `Open ${open === a ? "A" : "B"}` };
  const running = experiment.panels?.find((panel) => panel.status === "open");
  if (running) return { text: `The blind tasting is open, with ${blind.tasters} of ${experiment.planned_tasters} answers.`, href: `/qa/${running.id}`, label: "Continue tasting" };
  if (blind.result === "waiting") return { text: "Taste them blind: find out if people can tell the two beers apart.", action: "triangle" };
  return { text: "Read the result and decide." };
}

const CHECK_LABEL: Record<FairCheck["key"], string> = {
  changes: "One change only", og: "OG", mash_temperature_c: "Mash temperature", mash_ph: "Mash pH",
  pitch_temperature_c: "Pitch temperature", max_temperature_c: "Warmest fermentation", packaged_on: "Packaged",
};

export function checkText(check: FairCheck, gravity: GravityUnit, temps: UnitSystem): { label: string; text: string } {
  const label = CHECK_LABEL[check.key];
  if (check.key === "changes") {
    return { label, text: check.status === "ok" ? "Only the planned change differs in the recipe" : `${check.count} things changed, so you can't tell which one did it` };
  }
  if (check.status === "missing") return { label, text: "Not recorded for both" };
  const show = (value: string | null) =>
    check.key === "og" ? formatGravity(value ?? undefined, gravity) : check.key.endsWith("_c") ? formatTemp(value, temps, 1) : check.key === "mash_ph" ? Number(value).toFixed(2) : value ?? "–";
  const pair = `A ${show(check.control)}, B ${show(check.variant)}`;
  if (check.status === "ok") return { label, text: pair };
  return { label, text: `${pair}. ${check.key === "packaged_on" ? "More than a week apart, so one beer is older" : "Further apart than the change explains"}` };
}

/** "Found by 7 of 12 (8 needed)" for lists. */
export function blindText(blind: Blind): string {
  if (blind.result === "waiting") return "";
  return `${blind.correct} of ${blind.tasters} found the odd cup${blind.needed ? ` (${blind.needed} needed)` : ""}`;
}
