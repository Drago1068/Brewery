import type { Ingredient } from "@/lib/designer";
import type { DesignLine } from "@/lib/recipe";

const GRAMS_PER_LB = 453.59237;
const GRAMS_PER_OZ = 28.349523125;
const LITERS_PER_GAL = 3.785411784;

/** One editable row, amounts in US brewing units (grain lb, hops/other oz, liquid gal). */
export type EditLine = {
  key: string;
  ingredient_id: string;
  unit: DesignLine["unit"];
  display_unit: "lb" | "oz" | "gal" | "each";
  amount: string;
  use_stage: string;
  timing_minutes: string;
  alpha: string;
  whirlpool_temperature_c: string | null;
};

export type VersionSummary = {
  version_id: string;
  version_number: number;
  created_at: string;
  change_note: string | null;
  brewed: boolean;
};

export function displayUnit(unit: DesignLine["unit"], category: string): EditLine["display_unit"] {
  if (unit === "L") return "gal";
  if (unit === "each") return "each";
  return category === "FERMENTABLE" ? "lb" : "oz";
}

function trim(value: number, places: number): string {
  return String(Number(value.toFixed(places)));
}

export function toDisplay(amount: string | number, unit: EditLine["display_unit"]): string {
  const value = Number(amount);
  if (!Number.isFinite(value)) return String(amount);
  if (unit === "lb") return trim(value / GRAMS_PER_LB, 3);
  if (unit === "oz") return trim(value / GRAMS_PER_OZ, 3);
  if (unit === "gal") return trim(value / LITERS_PER_GAL, 3);
  return trim(value, 4);
}

/** Back to the stored unit (g, L or each), 4 decimals as the API allows. */
export function fromDisplay(amount: string, unit: EditLine["display_unit"]): string | undefined {
  const value = Number(amount.trim());
  if (!amount.trim() || !Number.isFinite(value) || value <= 0) return undefined;
  const factor = unit === "lb" ? GRAMS_PER_LB : unit === "oz" ? GRAMS_PER_OZ : unit === "gal" ? LITERS_PER_GAL : 1;
  return (value * factor).toFixed(4);
}

export function toEditLines(lines: DesignLine[], catalog: Ingredient[]): EditLine[] {
  const byId = new Map(catalog.map((item) => [item.id, item]));
  return lines.map((line, index) => {
    const unit = displayUnit(line.unit, byId.get(line.ingredient_id)?.category ?? "");
    return {
      key: `${line.ingredient_id}-${index}`,
      ingredient_id: line.ingredient_id,
      unit: line.unit,
      display_unit: unit,
      amount: toDisplay(line.amount, unit),
      use_stage: line.use_stage,
      timing_minutes: line.timing_minutes === null ? "" : String(line.timing_minutes),
      alpha: line.hop_alpha_acid_percent === null ? "" : String(Number(line.hop_alpha_acid_percent)),
      whirlpool_temperature_c: line.whirlpool_temperature_c,
    };
  });
}

export function newEditLine(item: Ingredient, key: string): EditLine {
  const stage =
    item.category === "FERMENTABLE" ? "MASH" : item.category === "HOP" ? "BOIL" : item.category === "YEAST" ? "FERMENTATION" : "MISCELLANEOUS";
  return {
    key,
    ingredient_id: item.id,
    unit: item.canonical_unit,
    display_unit: displayUnit(item.canonical_unit, item.category),
    amount: "",
    use_stage: stage,
    timing_minutes: stage === "BOIL" ? "60" : "",
    alpha: "",
    whirlpool_temperature_c: null,
  };
}

const TIMED = new Set(["BOIL", "FIRST_WORT", "WHIRLPOOL", "DRY_HOP", "FERMENTATION", "MASH"]);

/** API lines, or the first problem as a message naming the row. */
export function toPayloadLines(lines: EditLine[], catalog: Ingredient[]): { lines?: object[]; error?: string } {
  if (lines.length === 0) return { error: "Add at least one ingredient." };
  const byId = new Map(catalog.map((item) => [item.id, item]));
  const out = [];
  for (const line of lines) {
    const name = byId.get(line.ingredient_id)?.name ?? "An ingredient";
    const amount = fromDisplay(line.amount, line.display_unit);
    if (!amount) return { error: `${name}: amount must be a number above 0.` };
    let timing: number | null = null;
    if (line.timing_minutes.trim() && TIMED.has(line.use_stage)) {
      timing = Number(line.timing_minutes);
      if (!Number.isInteger(timing) || timing < 0 || timing > 10080) return { error: `${name}: time must be whole minutes.` };
    }
    if (line.use_stage === "BOIL" && timing === null) return { error: `${name}: boil additions need a time.` };
    let alpha: string | null = null;
    if (line.alpha.trim()) {
      const value = Number(line.alpha);
      if (!Number.isFinite(value) || value < 0 || value > 100) return { error: `${name}: alpha acid must be 0 to 100.` };
      alpha = value.toFixed(3);
    }
    out.push({
      ingredient_id: line.ingredient_id,
      amount,
      unit: line.unit,
      use_stage: line.use_stage,
      timing_minutes: timing,
      hop_alpha_acid_percent: alpha,
      whirlpool_temperature_c: line.use_stage === "WHIRLPOOL" ? line.whirlpool_temperature_c : null,
    });
  }
  return { lines: out };
}

export function gallonsToLiters(gallons: string): string | undefined {
  const value = Number(gallons);
  return gallons.trim() && Number.isFinite(value) && value > 0 ? (value * LITERS_PER_GAL).toFixed(3) : undefined;
}

export function versionLabel(version: VersionSummary): string {
  const date = version.created_at.slice(0, 10);
  const note = version.change_note ? ` · ${version.change_note}` : "";
  return `v${version.version_number} · ${date}${version.brewed ? " · brewed" : ""}${note}`;
}
