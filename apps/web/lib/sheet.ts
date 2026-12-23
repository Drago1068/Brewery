import type { Ingredient } from "./designer";
import type { DesignLine } from "./recipe";

export type CostLine = { ingredient_id: string; name: string; category: string; amount: string; unit: string; price_per_unit: string | null; cost: string | null };
export type RecipeCost = { total: string; per_pint: string | null; batch_size_liters: string | null; lines: CostLine[]; lines_without_price: number };

export type SheetLine = DesignLine & { percent?: string };
const HOT = ["FIRST_WORT", "BOIL", "WHIRLPOOL"];

/** Ingredient lines grouped the way brew day runs: water salts, grist (with %), hot-side
 * additions longest first, yeast, and everything after the boil in order. */
export function brewSheetSections(lines: DesignLine[], catalog: Ingredient[]) {
  const category = (line: DesignLine) => catalog.find((item) => item.id === line.ingredient_id)?.category ?? "";
  const grainLines = lines.filter((line) => ["FERMENTABLE", "ADJUNCT"].includes(category(line)) && line.use_stage === "MASH");
  const grist = grainLines.reduce((sum, line) => sum + Number(line.amount), 0);
  const grain: SheetLine[] = [...grainLines]
    .sort((a, b) => Number(b.amount) - Number(a.amount))
    .map((line) => ({ ...line, percent: grist > 0 ? ((Number(line.amount) / grist) * 100).toFixed(1) : "0" }));
  const water = lines.filter((line) => category(line) === "WATER_ADDITION");
  const yeast = lines.filter((line) => category(line) === "YEAST");
  const used = new Set([...grainLines, ...water, ...yeast]);
  const rest = lines.filter((line) => !used.has(line));
  const hotRank = (line: DesignLine) => HOT.indexOf(line.use_stage);
  const boil = rest
    .filter((line) => HOT.includes(line.use_stage))
    .sort((a, b) => hotRank(a) - hotRank(b) || (b.timing_minutes ?? 0) - (a.timing_minutes ?? 0));
  const later = rest.filter((line) => !HOT.includes(line.use_stage) && line.use_stage !== "MASH");
  const mashExtras = rest.filter((line) => line.use_stage === "MASH");
  return { grain, water: [...water, ...mashExtras], boil, yeast, later };
}
