import type { Ingredient } from "@/lib/designer";
import { fromDisplay, type EditLine } from "./recipeEdit";

/** BeerSmith-style live numbers for the recipe editor (from POST /recipe-calculations/preview). */
export type PreviewLine = { percent: string | null; gravity_points: string | null; ibu: string | null };
export type StyleRanges = Record<"og" | "fg" | "abv" | "ibu" | "srm", [string | null, string | null]>;
export type Preview = {
  outputs: Record<string, string | null> | null;
  lines: PreviewLine[];
  style: { name: string; guide: string; code: string | null; source: string; ranges: StyleRanges } | null;
  message: string | null;
};

export const PICKER_TABS = [
  { key: "FERMENTABLE", label: "Grain" },
  { key: "HOP", label: "Hops" },
  { key: "YEAST", label: "Yeast" },
  { key: "MISCELLANEOUS", label: "Misc" },
  { key: "WATER_ADDITION", label: "Water" },
] as const;

const num = (value: unknown) => {
  const n = Number(value);
  return value === null || value === undefined || value === "" || !Number.isFinite(n) ? undefined : n;
};
const trim = (n: number, places = 1) => String(Number(n.toFixed(places)));

/** The specs BeerSmith shows next to an ingredient, in one short line. */
export function ingredientSpec(item: Ingredient): string {
  const a = item.attributes ?? {};
  const parts: string[] = [];
  if (item.category === "FERMENTABLE") {
    const color = num(a.color_lovibond);
    const ppg = num(a.potential_ppg);
    if (color !== undefined) parts.push(`${trim(color)} °L`);
    if (ppg !== undefined) parts.push(`${trim(ppg)} PPG`);
  } else if (item.category === "HOP") {
    const alpha = num(a.alpha_acid_percent);
    if (alpha !== undefined) parts.push(`${trim(alpha)}% AA`);
    if (a.form) parts.push(String(a.form));
    if (a.origin) parts.push(String(a.origin));
  } else if (item.category === "YEAST") {
    const att = yeastAttenuation(item);
    if (att !== undefined) parts.push(`${trim(att * 100, 0)}% att.`);
  }
  return parts.join(" · ");
}

/** Average of the yeast's attenuation range as a fraction (BeerSmith uses the average). */
export function yeastAttenuation(item: Ingredient | undefined): number | undefined {
  if (!item || item.category !== "YEAST") return undefined;
  const a = item.attributes ?? {};
  const low = num(a.min_attenuation_percent);
  const high = num(a.max_attenuation_percent);
  const avg = low !== undefined && high !== undefined ? (low + high) / 2 : low ?? high ?? num(a.attenuation_percent);
  return avg === undefined || avg <= 0 ? undefined : Math.min(avg / 100, 1);
}

function fold(text: string) {
  return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

/** Catalog search: every word must match name or maker; names starting with the query first. */
export function searchIngredients(catalog: Ingredient[], query: string, category: string, limit = 40): Ingredient[] {
  const words = fold(query).split(/\s+/).filter(Boolean);
  const q = words.join(" ");
  const matches = catalog.filter((item) => {
    if (category && item.category !== category) return false;
    const hay = fold(`${item.name} ${item.manufacturer ?? ""}`);
    return words.every((word) => hay.includes(word));
  });
  const rank = (item: Ingredient) => (q && fold(item.name).startsWith(q) ? 0 : 1);
  return matches.sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name)).slice(0, limit);
}

export type RangeMark = { status: "low" | "ok" | "high" | "none"; left: number; width: number; marker: number };

/** Where a value sits on a style bar that reaches half the range past each end of the style range. */
export function rangeMark(value: number | undefined, range: [string | null, string | null] | undefined): RangeMark {
  const low = num(range?.[0]);
  const high = num(range?.[1]);
  if (value === undefined || low === undefined || high === undefined || high <= low) return { status: "none", left: 0, width: 0, marker: 0 };
  const pad = (high - low) * 0.5;
  const start = low - pad;
  const span = high + pad - start;
  const pct = (n: number) => Math.max(0, Math.min(100, ((n - start) / span) * 100));
  return {
    status: value < low ? "low" : value > high ? "high" : "ok",
    left: pct(low),
    width: pct(high) - pct(low),
    marker: pct(value),
  };
}

export function formatRange(metric: string, range: [string | null, string | null] | undefined): string {
  const low = num(range?.[0]);
  const high = num(range?.[1]);
  if (low === undefined || high === undefined) return "";
  const f = (n: number) => (metric === "og" || metric === "fg" ? n.toFixed(3) : trim(n));
  return `${f(low)}–${f(high)}`;
}

/** The rows that are complete enough to calculate, with their row keys in the same order. */
export function previewLines(lines: EditLine[]): { ingredients: object[]; keys: string[] } {
  const ingredients: object[] = [];
  const keys: string[] = [];
  for (const line of lines) {
    const amount = fromDisplay(line.amount, line.display_unit);
    if (!amount) continue;
    const timing = line.timing_minutes.trim() === "" ? null : Number(line.timing_minutes);
    const alpha = line.alpha.trim() === "" ? null : Number(line.alpha);
    ingredients.push({
      ingredient_id: line.ingredient_id,
      amount,
      unit: line.unit,
      use_stage: line.use_stage,
      timing_minutes: timing !== null && Number.isInteger(timing) && timing >= 0 && timing <= 10080 ? timing : line.use_stage === "BOIL" ? 0 : null,
      hop_alpha_acid_percent: alpha !== null && Number.isFinite(alpha) && alpha >= 0 && alpha <= 100 ? alpha.toFixed(3) : null,
      whirlpool_temperature_c: line.use_stage === "WHIRLPOOL" ? line.whirlpool_temperature_c : null,
    });
    keys.push(line.key);
  }
  return { ingredients, keys };
}

const SALT_NAMES: Record<string, string[]> = {
  gypsum: ["gypsum", "calcium sulfate"],
  cacl2: ["calcium chloride", "cacl"],
  epsom: ["epsom", "magnesium sulfate"],
  nacl: ["table salt", "canning salt", "kosher salt", "sodium chloride", "nacl"],
};
export const SALT_LIBRARY_NAME: Record<string, string> = {
  gypsum: "Gypsum (Calcium Sulfate)", cacl2: "Calcium Chloride", epsom: "Epsom Salt (MgSO4)", nacl: "Salt (NaCl)",
};

/** The brewer's library ingredient for a water salt (by name), weighed in grams. */
export function findSalt(catalog: Ingredient[], key: string): Ingredient | undefined {
  const names = SALT_NAMES[key] ?? [];
  return catalog.find((item) => item.canonical_unit === "g" && ["WATER_ADDITION", "MISCELLANEOUS"].includes(item.category) && names.some((name) => fold(item.name).includes(name)));
}
