import { formatAmount } from "./recipe";
import type { UnitSystem } from "./settings";

export type StockRow = {
  ingredient_id: string;
  name: string;
  category: string;
  unit: "g" | "L" | "each";
  on_hand: string;
  manufacturer?: string | null;
  /** Where it is bought: the usual source, else the latest lot's supplier. */
  source?: string | null;
  /** Storage places holding it now. */
  locations?: string[];
  specs?: Record<string, string>;
  price_per_unit?: string | null;
  /** Low-stock alert level in the ingredient's own unit. */
  reorder_at?: string | null;
  low?: boolean;
};
export type LotUse = { lot_code: string; amount: string };
/** One line of what a recipe needs; buy_cost is the missing part at the last price. */
export type NeedLine = StockRow & { needed: string; short: string; buy_cost: string | null };
export type StockOptions = { suppliers: string[]; locations: string[]; spec_keys: Record<string, string[]> };
export type Place = { id: string; name: string; in_stock: number };
export type Brewable = {
  recipe_id: string;
  version_id: string;
  name: string;
  style_name: string | null;
  batch_size_liters: string | null;
  color_srm: string | null;
  abv_percent: string | null;
  rating: number | null;
  ingredients: number;
  to_buy: NeedLine[];
  buy_cost: string;
  unpriced: number;
};
export type BatchStockLine = StockRow & { needed: string; short: string; taken: string; lots?: LotUse[] };
export type Lot = {
  id: string;
  lot_code: string;
  supplier: string | null;
  location?: string | null;
  purchase_date: string | null;
  received_quantity: string;
  remaining: string;
  cost: string | null;
  best_by_date: string | null;
  hop_alpha_acid_percent: string | null;
  yeast_manufactured_date: string | null;
  yeast_expiration_date: string | null;
  notes: string | null;
};
export type HistoryEntry = {
  at: string;
  kind: string;
  quantity: string;
  lot_code: string | null;
  batch: string | null;
  batch_id: string | null;
  note: string | null;
};
export type IngredientDetail = StockRow & { notes: string | null; suppliers?: string[]; all_locations?: string[]; usual_source?: string | null; usual_location?: string | null; spec_keys: string[]; lots: Lot[]; history: HistoryEntry[] };
export type BatchStock = { lines: BatchStockLine[]; taken: boolean };

const GRAMS_PER_LB = 453.59237;
const GRAMS_PER_OZ = 28.349523125;
const LITERS_PER_GAL = 3.785411784;
const LITERS_PER_FL_OZ = 0.0295735295625;

export const CATEGORY_LABELS: Record<string, string> = {
  FERMENTABLE: "Grains and sugars",
  HOP: "Hops",
  YEAST: "Yeast",
  ADJUNCT: "Adjuncts",
  WATER_ADDITION: "Water salts and acids",
  MISCELLANEOUS: "Other",
};

/** The unit a brewer types amounts in: grain by the pound (kg), hops and salts by the ounce (g). */
export function inputUnit(row: Pick<StockRow, "category" | "unit">, system: UnitSystem): { label: string; factor: number } {
  if (row.unit === "each") return { label: row.category === "YEAST" ? "packs" : "each", factor: 1 };
  const bulk = row.category === "FERMENTABLE" || row.category === "ADJUNCT";
  // Acids and flavorings come in small bottles, so US amounts are typed in fluid ounces.
  if (row.unit === "L" && system === "us") return bulk ? { label: "gal", factor: LITERS_PER_GAL } : { label: "fl oz", factor: LITERS_PER_FL_OZ };
  if (row.unit === "L") return { label: "L", factor: 1 };
  if (system === "us") return bulk ? { label: "lb", factor: GRAMS_PER_LB } : { label: "oz", factor: GRAMS_PER_OZ };
  return bulk ? { label: "kg", factor: 1000 } : { label: "g", factor: 1 };
}

/** Typed amount -> canonical unit as a string for the API; throws a readable message. */
export function toCanonical(text: string, row: Pick<StockRow, "category" | "unit">, system: UnitSystem): string {
  const value = Number(text.trim());
  if (!text.trim() || !Number.isFinite(value) || value < 0) throw new Error("Enter an amount, like 12.5");
  return (value * inputUnit(row, system).factor).toFixed(4);
}

/** Canonical amount -> the number shown in the input box, in the brewer's unit. */
export function fromCanonical(amount: string | number, row: Pick<StockRow, "category" | "unit">, system: UnitSystem): string {
  const value = Number(amount) / inputUnit(row, system).factor;
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}

export function formatStock(amount: string | number, row: Pick<StockRow, "category" | "unit">, system: UnitSystem): string {
  const value = Number(amount);
  if (row.unit === "each") {
    const count = Number(value.toFixed(2));
    return `${count} ${count === 1 && row.category === "YEAST" ? "pack" : inputUnit(row, system).label}`;
  }
  if (value === 0) return `0 ${inputUnit(row, system).label}`;
  return formatAmount(value, row.unit, system);
}

/** Search box filter on name, brand, source and storage place; with no search and showAll off, only what is on hand. */
export function visibleRows(rows: StockRow[], search: string, showAll = false): StockRow[] {
  const query = search.trim().toLowerCase();
  if (query) return rows.filter((row) => `${row.name} ${row.manufacturer ?? ""} ${row.source ?? ""} ${(row.locations ?? []).join(" ")}`.toLowerCase().includes(query));
  return showAll ? rows : rows.filter((row) => Number(row.on_hand) !== 0);
}

/** BeerSmith-style tabs: one per ingredient type. */
export const STOCK_TABS: { key: string; label: string; categories: string[] }[] = [
  { key: "grain", label: "Grains", categories: ["FERMENTABLE", "ADJUNCT"] },
  { key: "hops", label: "Hops", categories: ["HOP"] },
  { key: "yeast", label: "Yeast", categories: ["YEAST"] },
  { key: "misc", label: "Misc", categories: ["MISCELLANEOUS"] },
  { key: "water", label: "Water", categories: ["WATER_ADDITION"] },
];

const SPEC_LABELS: Record<string, string> = {
  type: "Type",
  origin: "Origin",
  color_lovibond: "Color",
  potential_ppg: "Potential",
  yield_percent: "Yield",
  protein_percent: "Protein",
  moisture_percent: "Moisture",
  diastatic_power_lintner: "Diastatic power",
  max_in_batch_percent: "Max in batch",
  form: "Form",
  alpha_acid_percent: "Alpha acid",
  beta_acid_percent: "Beta acid",
  hsi_percent: "HSI (storage loss)",
  yeast_form: "Form",
  product_id: "Product",
  min_attenuation_percent: "Attenuation low",
  max_attenuation_percent: "Attenuation high",
  flocculation: "Flocculation",
  min_temperature_c: "Temp low",
  max_temperature_c: "Temp high",
  alcohol_tolerance_percent: "Alcohol tolerance",
  best_for: "Best for",
  use_for: "Use for",
  strength_percent: "Strength",
};

export function specLabel(key: string): string {
  return SPEC_LABELS[key] ?? key.replace(/_/g, " ");
}

const trim = (value: number, places = 1) => String(Number(value.toFixed(places)));

/** A spec as a brewer reads it: 3.5 °L, 37 ppg, 12.5%, 64 °F. Temperatures are stored in °C. */
export function formatSpec(key: string, value: string | undefined | null, system: UnitSystem = "us"): string {
  if (value === undefined || value === null || value === "") return "";
  const number = Number(value);
  if (!Number.isFinite(number)) return value;
  if (key === "color_lovibond") return `${trim(number)} °L`;
  if (key === "potential_ppg") return `${trim(number, 0)} ppg`;
  if (key === "diastatic_power_lintner") return `${trim(number, 0)} °Lintner`;
  if (key.endsWith("_temperature_c")) return system === "us" ? `${trim(number * 1.8 + 32, 0)} °F` : `${trim(number)} °C`;
  if (key.endsWith("_percent")) return `${trim(number)}%`;
  return value;
}

/** Spec box value -> what the API stores (°F typed back to °C). */
export function specToStore(key: string, text: string, system: UnitSystem = "us"): string | null {
  const value = text.trim().replace(/\s*(°[FCL]|%|ppg|°Lintner)$/i, "");
  if (!value) return null;
  if (key.endsWith("_temperature_c") && system === "us" && Number.isFinite(Number(value))) return trim((Number(value) - 32) / 1.8);
  return value;
}

/** Spec value -> what goes in the edit box. */
export function specToInput(key: string, value: string | undefined, system: UnitSystem = "us"): string {
  if (!value) return "";
  if (key.endsWith("_temperature_c") && system === "us" && Number.isFinite(Number(value))) return trim(Number(value) * 1.8 + 32, 0);
  return value;
}

/** The two or three specs that matter in the list, like BeerSmith's columns. */
export function keySpecs(row: StockRow, system: UnitSystem = "us"): string {
  const s = row.specs ?? {};
  const pick = (keys: string[]) => keys.map((k) => formatSpec(k, s[k], system)).filter(Boolean).join(" · ");
  if (row.category === "FERMENTABLE" || row.category === "ADJUNCT") return pick(["color_lovibond", "potential_ppg"]);
  if (row.category === "HOP") return [formatSpec("alpha_acid_percent", s.alpha_acid_percent, system) && `${formatSpec("alpha_acid_percent", s.alpha_acid_percent, system)} AA`, s.form].filter(Boolean).join(" · ");
  if (row.category === "YEAST") {
    const att = s.min_attenuation_percent && s.max_attenuation_percent ? `${trim(Number(s.min_attenuation_percent), 0)}-${trim(Number(s.max_attenuation_percent), 0)}% att` : "";
    return [s.product_id, att, s.flocculation].filter(Boolean).join(" · ");
  }
  return s.use_for ?? "";
}

/** Price per lb / oz / pack from the API's price per gram, liter or each. */
export function formatPrice(pricePerUnit: string | null | undefined, row: Pick<StockRow, "category" | "unit">, system: UnitSystem): string {
  if (pricePerUnit === null || pricePerUnit === undefined || pricePerUnit === "") return "";
  const unit = inputUnit(row, system);
  const label = unit.label === "packs" ? "pack" : unit.label;
  return `$${(Number(pricePerUnit) * unit.factor).toFixed(2)}/${label}`;
}

/** Shelf value of what is on hand. */
export function stockValue(rows: StockRow[]): number {
  return rows.reduce((sum, row) => sum + Math.max(0, Number(row.on_hand)) * Number(row.price_per_unit ?? 0), 0);
}

const HISTORY_LABELS: Record<string, string> = {
  PURCHASE: "Bought",
  ADJUSTMENT: "Counted",
  CONSUMPTION: "Used",
  RETURN: "Put back",
  WASTE: "Thrown out",
};

export function historyLabel(kind: string): string {
  return HISTORY_LABELS[kind] ?? kind.toLowerCase();
}

/** Signed change to the shelf for a history line. */
export function historySign(entry: Pick<HistoryEntry, "kind" | "quantity">): number {
  const value = Number(entry.quantity);
  return entry.kind === "CONSUMPTION" || entry.kind === "WASTE" ? -value : value;
}

/** Shopping list text to copy into a message or notes app. */
export function shoppingList(lines: Pick<NeedLine, "short" | "name" | "category" | "unit">[], system: UnitSystem): string {
  return lines
    .filter((line) => Number(line.short) > 0)
    .map((line) => `${formatStock(line.short, line, system)} ${line.name}`)
    .join("\n");
}

/** Ingredients at or below their low-stock alert level, lowest share first. */
export function lowStock(rows: StockRow[]): StockRow[] {
  return rows
    .filter((row) => row.low)
    .sort((a, b) => Number(a.on_hand) / (Number(a.reorder_at) || 1) - Number(b.on_hand) / (Number(b.reorder_at) || 1));
}

export type BeerSmithImportResult = {
  files: string[];
  ingredients_created: number;
  ingredients_described: number;
  opening_lots: number;
  inventory_updated: number;
  inventory_cleared?: number;
  inventory_value: string;
  warnings: string[];
};

/** One line on what a BeerSmith library import changed. */
export function beerSmithSummary(result: BeerSmithImportResult): string {
  const parts = [
    `Read ${result.files.map((name) => name.replace(".bsmx", "")).join(", ")}`,
    `${result.inventory_updated} amount${result.inventory_updated === 1 ? "" : "s"} updated from BeerSmith`,
    `${result.opening_lots} new in stock`,
  ];
  if (result.inventory_cleared) parts.push(`${result.inventory_cleared} no longer in BeerSmith, set to zero`);
  if (result.ingredients_created) parts.push(`${result.ingredients_created} new ingredient${result.ingredients_created === 1 ? "" : "s"}`);
  return `${parts.join(" · ")}.`;
}

/** The storage filter on the Inventory page: a place's name, or NO_PLACE for stock without one. */
export const NO_PLACE = "\u0000none";
export function inPlace(row: Pick<StockRow, "locations">, place: string): boolean {
  if (!place) return true;
  const places = row.locations ?? [];
  return place === NO_PLACE ? places.length === 0 : places.includes(place);
}

/** "You have 5 of 7 ingredients" and what is missing. */
export function needSummary(lines: NeedLine[]): { have: number; missing: NeedLine[]; cost: number; unpriced: number } {
  const missing = lines.filter((line) => Number(line.short) > 0);
  return {
    have: lines.length - missing.length,
    missing,
    cost: missing.reduce((sum, line) => sum + Number(line.buy_cost ?? 0), 0),
    unpriced: missing.filter((line) => line.buy_cost === null).length,
  };
}

/** "about $12.50", "at least $12.50" when a price is unknown, or nothing when none is known. */
export function buyCost(cost: number, unpriced: number, missing: number): string {
  if (!missing || unpriced === missing) return "";
  return `${unpriced ? "at least" : "about"} $${cost.toFixed(2)}`;
}

/** Types a brewer can add, in tab order, with the amount choices where the type leaves one. */
export const NEW_TYPES = [
  { key: "FERMENTABLE", label: "Grain or sugar" },
  { key: "HOP", label: "Hop" },
  { key: "YEAST", label: "Yeast" },
  { key: "MISCELLANEOUS", label: "Misc" },
  { key: "WATER_ADDITION", label: "Water salt or acid" },
] as const;
export type NewType = (typeof NEW_TYPES)[number]["key"];

/** Suggestions for the free-text specs, per type. */
export const SPEC_CHOICES: Record<string, Record<string, string[]>> = {
  FERMENTABLE: { type: ["Grain", "Extract", "Dry Extract", "Sugar", "Adjunct"] },
  HOP: { type: ["Bittering", "Aroma", "Both"], form: ["pellet", "leaf", "cryo", "plug", "extract"] },
  YEAST: { type: ["Ale", "Lager", "Wheat", "Belgian", "Kveik", "Brett", "Bacteria", "Wine"], yeast_form: ["Dry", "Liquid", "Slurry", "Slant"], flocculation: ["Low", "Medium", "High", "Very High"] },
  MISCELLANEOUS: { type: ["Fining", "Yeast nutrient", "Spice", "Herb", "Fruit", "Flavor", "Enzyme", "Other"] },
  WATER_ADDITION: { type: ["Salt", "Acid", "Chlorine removal"] },
};

export function defaultUnit(type: string): StockRow["unit"] {
  return type === "YEAST" ? "each" : "g";
}
