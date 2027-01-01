import { toDisplay, type EditLine } from "./recipeEdit";

/** Plus and minus on the recipe numbers (POST /recipe-calculations/adjust). */
export type AdjustMetric = "og" | "fg" | "abv" | "ibu" | "srm";
export type Direction = "up" | "down";
export type AdjustResult = { amounts: (string | null)[]; apparent_attenuation: string; mash_temperature_c: string | null; explanation: string };
export const STEP_LABEL: Record<AdjustMetric, string> = { og: "0.002", fg: "0.001", abv: "0.2%", ibu: "2", srm: "0.5" };
export const METRIC_LABEL: Record<AdjustMetric, string> = { og: "OG", fg: "FG", abv: "ABV", ibu: "IBU", srm: "SRM" };

type MashRow = { name: string; temp: string; minutes: string };
/** One press, with what it replaced, so it can be undone. */
export type Press = {
  metric: AdjustMetric;
  direction: Direction;
  explanation: string;
  amounts: Record<string, string>;
  attenuation: string;
  mash?: { index: number; temp: string };
};

/** The mash rest that sets fermentability: the longest one between 140 and 167 °F (60 to 75 °C). */
export function mainRest(mash: MashRow[], metric: boolean): number {
  const [low, high] = metric ? [60, 75] : [140, 167];
  let best = -1;
  mash.forEach((step, index) => {
    const temp = Number(step.temp);
    if (!step.temp.trim() || !(temp >= low && temp <= high)) return;
    if (best < 0 || (Number(step.minutes) || 0) > (Number(mash[best].minutes) || 0)) best = index;
  });
  return best;
}

/** Weighable amounts: 0.01 lb, oz or kg, 0.1 g. Small additions keep three decimals. */
function weighable(grams: string, unit: EditLine["display_unit"]): string {
  const exact = Number(toDisplay(grams, unit));
  return exact < 0.1 ? String(exact) : String(Number(exact.toFixed(unit === "g" ? 1 : 2)));
}

/** The new amounts on their rows, and what those rows said before. `keys` match `amounts`. */
export function applyAmounts(lines: EditLine[], keys: string[], amounts: (string | null)[]): { lines: EditLine[]; before: Record<string, string> } {
  const before: Record<string, string> = {};
  const next = lines.map((line) => {
    const amount = amounts[keys.indexOf(line.key)];
    if (!amount) return line;
    before[line.key] = line.amount;
    return { ...line, amount: weighable(amount, line.display_unit) };
  });
  return { lines: next, before };
}

/** Every row the buttons changed, first amount to current amount. */
export function amountChanges(presses: Press[], lines: EditLine[]): { key: string; before: string; after: string; unit: string }[] {
  return lines.flatMap((line) => {
    const first = presses.find((press) => line.key in press.amounts)?.amounts[line.key];
    return first === undefined || first === line.amount ? [] : [{ key: line.key, before: first, after: line.amount, unit: line.display_unit }];
  });
}

/** ?adjust=og:up, from the buttons on the saved recipe. */
export function adjustFromSearch(search: string): { metric: AdjustMetric; direction: Direction } | null {
  const [metric, direction] = (new URLSearchParams(search).get("adjust") ?? "").split(":");
  return metric in STEP_LABEL && (direction === "up" || direction === "down") ? { metric: metric as AdjustMetric, direction } : null;
}
