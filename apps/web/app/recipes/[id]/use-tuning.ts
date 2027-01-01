"use client";

import { useEffect, useMemo, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { Ingredient } from "@/lib/designer";
import type { MashStep } from "@/lib/process";
import type { Checks, RecipeDesign } from "@/lib/recipe";
import { addStep, applyAmounts, changeSummary, mainRest, type AdjustResult, type Step } from "@/lib/recipeAdjust";
import { previewLines } from "@/lib/recipeDesign";
import { fromDisplay, toEditLines } from "@/lib/recipeEdit";
import type { UnitSystem } from "@/lib/settings";

type Tuned = { steps: Step[]; result?: AdjustResult };

const saccharification = (mash: MashStep[]) =>
  mainRest(mash.map((step) => ({ name: step.name, temp: step.temperature_c ?? "", minutes: String(step.minutes ?? "") })), true);
const numbersOf = (result: AdjustResult) =>
  Object.fromEntries(Object.entries(result.outputs).filter((entry): entry is [string, string] => entry[1] !== null));

/** Sliders and another style on a saved recipe. Every move is worked out again from the
 * saved version, and nothing is stored until `saveAs`. */
export function useTuning(versionId: string, design: RecipeDesign | undefined, checks: Checks | undefined, catalog: Ingredient[], units: UnitSystem) {
  const [tuned, setTuned] = useState<Tuned>({ steps: [] });
  const [style, setStyle] = useState(""); // "" = the recipe's own style
  const [styleChecks, setStyleChecks] = useState<Checks>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!style) return;
    let current = true;
    apiFetch<Checks>(`/recipe-versions/${versionId}/checks?style=${encodeURIComponent(style)}`)
      .then((loaded) => { if (current) setStyleChecks(loaded); })
      .catch((cause: Error) => { if (current) setError(cause.message); });
    return () => { current = false; };
  }, [versionId, style]);

  const saved = useMemo(() => (design ? toEditLines(design.ingredients, catalog, units) : []), [design, catalog, units]);

  async function apply(steps: Step[]) {
    setError("");
    if (!steps.length) { setTuned({ steps }); return; }
    if (!design) return;
    setBusy(true);
    try {
      const mash = design.process?.mash.steps ?? [];
      const rest = saccharification(mash);
      const result = await apiFetch<AdjustResult>("/recipe-calculations/adjust", {
        method: "POST",
        body: JSON.stringify({
          equipment_profile_id: design.equipment_profile_id,
          batch_size_liters: design.batch_size_liters,
          boil_duration_minutes: design.boil_duration_minutes ?? 0,
          apparent_attenuation: design.calculations.apparent_attenuation_assumption ?? null,
          source_version_id: versionId,
          ingredients: previewLines(saved).ingredients,
          mash_temperature_c: rest >= 0 ? mash[rest].temperature_c : null,
          steps,
        }),
      });
      setTuned({ steps, result });
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  // The recipe as the sliders left it, in the amounts you would weigh.
  const tunedDesign = useMemo(() => {
    const result = tuned.result;
    if (!design || !result) return design;
    const { lines, before } = applyAmounts(saved, previewLines(saved).keys, result.amounts);
    const mash = design.process?.mash.steps ?? [];
    const rest = result.changes.some((change) => change.metric === "fg") ? saccharification(mash) : -1;
    return {
      ...design,
      ingredients: design.ingredients.map((line, index) => (lines[index].key in before ? { ...line, amount: fromDisplay(lines[index].amount, lines[index].display_unit) ?? line.amount } : line)),
      calculations: { ...design.calculations, ...numbersOf(result), apparent_attenuation_assumption: result.apparent_attenuation },
      process: design.process && rest >= 0
        ? { ...design.process, mash: { ...design.process.mash, steps: mash.map((step, index) => (index === rest ? { ...step, temperature_c: result.mash_temperature_c } : step)) } }
        : design.process,
    };
  }, [design, saved, tuned.result]);

  /** Save as: the same name is the next version of this recipe, another name a new recipe. */
  async function saveAs(name: string): Promise<string | undefined> {
    if (!design || !tunedDesign || !tuned.result) return undefined;
    setError("");
    setBusy(true);
    const separate = name.trim() !== design.name.trim();
    const moved = changeSummary(tuned.result.changes, "sg") + (style ? `, as ${style}` : "");
    const fg = tuned.result.changes.some((change) => change.metric === "fg");
    try {
      const created = await apiFetch<{ version_id: string }>(`/recipe-versions/${versionId}/new-version`, {
        method: "POST",
        body: JSON.stringify({
          change_note: (separate ? `From ${design.name} v${design.version_number}: ${moved}` : moved).slice(0, 500),
          ...(separate && { new_recipe_name: name.trim() }),
          ...(style && { style_name: style }),
          ...(fg && { apparent_attenuation: tuned.result.apparent_attenuation }),
          ...(fg && { mash_steps: tunedDesign.process?.mash.steps.map((step) => ({ ...step, minutes: step.minutes ?? 0 })) }),
          ingredients: tunedDesign.ingredients,
        }),
      });
      return created.version_id;
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
      return undefined;
    }
  }

  return {
    ...tuned,
    design: tunedDesign,
    saveAs,
    busy,
    error,
    style,
    checks: style ? styleChecks : checks,
    canMove: Boolean(design?.equipment_profile_id && Number(design.batch_size_liters) > 0),
    move: (step: Step) => apply(addStep(tuned.steps, step)),
    undo: () => apply(tuned.steps.slice(0, -1)),
    reset: () => apply([]),
    pickStyle: (name: string) => { setStyle(name); setStyleChecks(undefined); setError(""); },
  };
}
