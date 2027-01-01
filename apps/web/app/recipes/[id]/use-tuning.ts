"use client";

import { useEffect, useMemo, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { Ingredient } from "@/lib/designer";
import type { Checks, RecipeDesign } from "@/lib/recipe";
import { addStep, applyAmounts, mainRest, type AdjustResult, type Step } from "@/lib/recipeAdjust";
import { previewLines } from "@/lib/recipeDesign";
import { toEditLines } from "@/lib/recipeEdit";
import type { UnitSystem } from "@/lib/settings";

type Tuned = { steps: Step[]; result?: AdjustResult };

/** Trying other numbers or another style on a saved recipe. Every move is worked out again
 * from the saved version, and nothing is stored. */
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
      const rest = mainRest(mash.map((step) => ({ name: step.name, temp: step.temperature_c ?? "", minutes: String(step.minutes ?? "") })), true);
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

  const changed = tuned.result ? applyAmounts(saved, previewLines(saved).keys, tuned.result.amounts) : { lines: saved, before: {} };
  return {
    ...tuned,
    ...changed,
    busy,
    error,
    style,
    checks: style ? styleChecks : checks,
    canMove: Boolean(design?.equipment_profile_id && Number(design.batch_size_liters) > 0),
    move: (step: Step) => apply(addStep(tuned.steps, step)),
    undo: () => apply(tuned.steps.slice(0, -1)),
    reset: () => { setStyle(""); setStyleChecks(undefined); void apply([]); },
    pickStyle: (name: string) => { setStyle(name); setStyleChecks(undefined); setError(""); },
  };
}
