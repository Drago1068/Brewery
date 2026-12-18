import type { EditLine } from "./recipeEdit";
import { toDisplay } from "./recipeEdit";
import { tempInput } from "./process";
import type { UnitSystem } from "./settings";

export type Confidence = "low" | "medium" | "high";

export type Finding = { topic: string; observed: string; likely_cause: string; evidence: string; confidence: Confidence };

/** One proposed change, pinned by the server to a line or step of the version. */
export type DraftChange = {
  kind: "ingredient_amount" | "ingredient_time" | "remove_ingredient" | "mash_temperature" | "mash_ph" | "fermentation_temperature" | "other";
  change: string;
  why: string;
  confidence: Confidence;
  applies: boolean;
  problem?: string;
  ingredient_id?: string;
  ingredient?: string;
  use_stage?: string;
  timing_minutes?: number | null;
  amount?: string;
  minutes?: number;
  step?: number;
  temperature_c?: string;
  ph?: string;
};

export type BatchDiagnosis = {
  id: string;
  batch_id: string;
  recipe_version_id: string;
  created_at: string;
  model: string;
  diagnosis: { summary: string; findings: Finding[]; change_note: string; measure_next_time: string[] };
  draft: DraftChange[];
  accepted_version_id: string | null;
};

/** The part of the edit form's process draft that a diagnosis can change. */
export type ProcessPart = {
  mashPh: string;
  mash: { name: string; temp: string; minutes: string }[];
  fermentation: { profile: string; steps: { name: string; days: string; temp: string; end: string }[] } | null;
};

function sameLine(line: EditLine, change: DraftChange): boolean {
  const timing = change.timing_minutes === null || change.timing_minutes === undefined ? "" : String(change.timing_minutes);
  return line.ingredient_id === change.ingredient_id && line.use_stage === change.use_stage && line.timing_minutes === timing;
}

/**
 * Apply the changes that can be applied to the edit form's state. Returns the new
 * lines and process, which form sections changed (so they are sent on save), the keys
 * of the changed ingredient rows (to highlight them) and the changes left to do by hand.
 */
export function applyDraft<P extends ProcessPart>(
  lines: EditLine[],
  process: P | undefined,
  draft: DraftChange[],
  units: UnitSystem,
): { lines: EditLine[]; process: P | undefined; dirty: string[]; changedKeys: string[]; byHand: DraftChange[] } {
  let nextLines = lines.map((line) => ({ ...line }));
  let next = process ? { ...process, mash: process.mash.map((s) => ({ ...s })), fermentation: process.fermentation ? { ...process.fermentation, steps: process.fermentation.steps.map((s) => ({ ...s })) } : null } : undefined;
  const dirty = new Set<string>();
  const changedKeys = new Set<string>();
  const byHand: DraftChange[] = [];

  for (const change of draft) {
    let done = false;
    if (change.applies) {
      if (change.kind === "ingredient_amount" || change.kind === "ingredient_time" || change.kind === "remove_ingredient") {
        const line = nextLines.find((entry) => sameLine(entry, change));
        if (line) {
          if (change.kind === "remove_ingredient") nextLines = nextLines.filter((entry) => entry.key !== line.key);
          else {
            if (change.kind === "ingredient_amount" && change.amount) line.amount = toDisplay(change.amount, line.display_unit);
            if (change.kind === "ingredient_time" && change.minutes !== undefined) line.timing_minutes = String(change.minutes);
            changedKeys.add(line.key);
          }
          done = true;
        }
      } else if (next && change.kind === "mash_temperature" && change.step && next.mash[change.step - 1] && change.temperature_c) {
        const step = next.mash[change.step - 1];
        step.temp = tempInput(change.temperature_c, units);
        if (!step.minutes.trim()) step.minutes = "60";
        dirty.add("mash");
        done = true;
      } else if (next && change.kind === "fermentation_temperature" && change.step && next.fermentation?.steps[change.step - 1] && change.temperature_c) {
        next.fermentation.steps[change.step - 1].temp = tempInput(change.temperature_c, units);
        dirty.add("fermentation");
        done = true;
      } else if (next && change.kind === "mash_ph" && change.ph) {
        next = { ...next, mashPh: String(Number(change.ph)) };
        dirty.add("mashPh");
        done = true;
      }
    }
    if (!done) byHand.push(change);
  }
  return { lines: nextLines, process: next as P | undefined, dirty: [...dirty], changedKeys: [...changedKeys], byHand };
}
