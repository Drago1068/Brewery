import { formatAmount } from "./recipe";
import type { UnitSystem } from "./settings";

export type StockRow = { ingredient_id: string; name: string; category: string; unit: "g" | "L" | "each"; on_hand: string };
export type BatchStockLine = StockRow & { needed: string; short: string; taken: string };
export type BatchStock = { lines: BatchStockLine[]; taken: boolean };

const GRAMS_PER_LB = 453.59237;
const GRAMS_PER_OZ = 28.349523125;
const LITERS_PER_GAL = 3.785411784;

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
  if (row.unit === "L") return system === "us" ? { label: "gal", factor: LITERS_PER_GAL } : { label: "L", factor: 1 };
  const bulk = row.category === "FERMENTABLE" || row.category === "ADJUNCT";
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
  if (row.unit === "each") return `${Number(value.toFixed(2))} ${inputUnit(row, system).label}`;
  if (value === 0) return `0 ${inputUnit(row, system).label}`;
  return formatAmount(value, row.unit, system);
}

/** Search box filter; with no search, only what is on hand (never-stocked ingredients hidden). */
export function visibleRows(rows: StockRow[], search: string): StockRow[] {
  const query = search.trim().toLowerCase();
  if (query) return rows.filter((row) => row.name.toLowerCase().includes(query));
  return rows.filter((row) => Number(row.on_hand) !== 0);
}

/** Shopping list text to copy into a message or notes app. */
export function shoppingList(lines: BatchStockLine[], system: UnitSystem): string {
  return lines
    .filter((line) => Number(line.short) > 0)
    .map((line) => `${formatStock(line.short, line, system)} ${line.name}`)
    .join("\n");
}
