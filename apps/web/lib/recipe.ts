import type { Ingredient } from "@/lib/designer";
import type { Process } from "@/lib/process";
import type { UnitSystem } from "@/lib/settings";

export type CheckStatus = "ok" | "low" | "high" | "missing" | "info";
export type Finding = { check: string; status: CheckStatus; message: string; value?: string; expected?: string };
export type Checks = {
  recipe_version_id: string;
  style: { name: string; guide: string; code: string; source?: "built-in" | "imported"; ranges?: Record<string, [string | null, string | null]> } | null;
  findings: Finding[];
  summary: Record<CheckStatus, number>;
};
export type DesignLine = {
  ingredient_id: string;
  amount: string;
  unit: "g" | "L" | "each";
  use_stage: string;
  timing_minutes: number | null;
  hop_alpha_acid_percent: string | null;
  whirlpool_temperature_c: string | null;
};
export type RecipeDesign = {
  recipe_id: string;
  version_id: string;
  version_number: number;
  name: string;
  style_name?: string | null;
  boil_duration_minutes?: number | null;
  batch_size_liters: string;
  calculations: Record<string, string>;
  ingredients: DesignLine[];
  equipment_profile_id?: string | null;
  process?: Process;
};
export type IngredientRow = { key: string; name: string; category: string; amount: string; use: string };

const STATUS_ORDER: CheckStatus[] = ["high", "low", "missing", "info", "ok"];
const CATEGORY_ORDER = ["FERMENTABLE", "HOP", "YEAST"];
const GRAMS_PER_LB = 453.59237;
const GRAMS_PER_OZ = 28.349523125;
const LITERS_PER_GAL = 3.785411784;

/** Problems first, then notes, then passes; stable within a status. */
export function sortFindings(findings: Finding[]): Finding[] {
  return [...findings].sort((a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status));
}

export function statusLabel(status: CheckStatus): string {
  return { ok: "In range", low: "Low", high: "High", missing: "Missing", info: "Note" }[status];
}

/** US brewing units: grains in lb, hops and small additions in oz, liquids in gal.
 * Metric: kg from 1 kg up, else g; liquids in L, small ones in ml. */
export function formatAmount(amount: string | number, unit: DesignLine["unit"], system: UnitSystem = "us"): string {
  const value = Number(amount);
  if (!Number.isFinite(value)) return String(amount);
  if (system === "metric") {
    if (unit === "g") return value >= 1000 ? `${(value / 1000).toFixed(2)} kg` : `${value.toFixed(value < 10 ? 1 : 0)} g`;
    if (unit === "L") return value < 1 ? `${(value * 1000).toFixed(0)} ml` : `${value.toFixed(2)} L`;
    return `${value} each`;
  }
  if (unit === "g") return value >= GRAMS_PER_LB ? `${(value / GRAMS_PER_LB).toFixed(2)} lb` : `${(value / GRAMS_PER_OZ).toFixed(2)} oz`;
  if (unit === "L") {
    // Small liquid additions (BeerSmith tsp/fl oz) would round to 0.00 gal.
    if (value * 202.884 < 6) return `${(value * 202.884).toFixed(1)} tsp`;
    if (value < LITERS_PER_GAL / 10) return `${(value * 33.814).toFixed(1)} fl oz`;
    return `${(value / LITERS_PER_GAL).toFixed(2)} gal`;
  }
  return `${value} each`;
}

/** A batch or water volume in the chosen units, e.g. "10.0 gal" or "37.9 L". */
export function formatVolume(liters: string | number | null | undefined, system: UnitSystem = "us"): string {
  const value = Number(liters);
  if (liters === null || liters === undefined || liters === "" || !Number.isFinite(value)) return "–";
  return system === "metric" ? `${value.toFixed(1)} L` : `${(value / LITERS_PER_GAL).toFixed(1)} gal`;
}

export function litersToGallons(liters: string | number): string {
  const value = Number(liters);
  return Number.isFinite(value) ? (value / LITERS_PER_GAL).toFixed(1) : "-";
}

function useLabel(line: DesignLine, system: UnitSystem): string {
  const stage = line.use_stage.replace("_", " ").toLowerCase();
  const parts = [stage.charAt(0).toUpperCase() + stage.slice(1)];
  if (line.timing_minutes !== null && line.use_stage !== "DRY_HOP") parts.push(`${line.timing_minutes} min`);
  if (line.whirlpool_temperature_c !== null) {
    const celsius = Number(line.whirlpool_temperature_c);
    parts.push(system === "metric" ? `${Math.round(celsius)}°C` : `${Math.round(celsius * 1.8 + 32)}°F`);
  }
  if (line.hop_alpha_acid_percent !== null) parts.push(`${Number(line.hop_alpha_acid_percent)}% AA`);
  return parts.join(" · ");
}

/** Name each line from the catalog and order it grains, hops, yeast, then the rest. */
export function ingredientRows(lines: DesignLine[], catalog: Ingredient[], system: UnitSystem = "us"): IngredientRow[] {
  const byId = new Map(catalog.map((item) => [item.id, item]));
  const rank = (category: string) => {
    const index = CATEGORY_ORDER.indexOf(category);
    return index === -1 ? CATEGORY_ORDER.length : index;
  };
  return lines
    .map((line, index) => {
      const item = byId.get(line.ingredient_id);
      return {
        key: `${line.ingredient_id}-${index}`,
        name: item?.name ?? "Unknown ingredient",
        category: item?.category ?? "OTHER",
        amount: formatAmount(line.amount, line.unit, system),
        use: useLabel(line, system),
      };
    })
    .sort((a, b) => rank(a.category) - rank(b.category));
}
