import { formatGravity, type GravityUnit } from "./gravity";
import { rangeMark } from "./recipeDesign";
import { toDisplay, type EditLine } from "./recipeEdit";

/** Sliders on the recipe numbers (POST /recipe-calculations/adjust). */
export type AdjustMetric = "og" | "fg" | "abv" | "ibu" | "srm";
/** One slider moved to a value, or the recipe fitted to a style. */
export type Step = { metric: AdjustMetric; value: string } | { metric: "fit"; style: string };
export type Change = { metric: AdjustMetric; before: string; after: string; explanation: string };
export type AdjustResult = {
  amounts: (string | null)[];
  apparent_attenuation: string;
  mash_temperature_c: string | null;
  outputs: Record<string, string | null>;
  changes: Change[];
  problems: string[];
};
type Range = [string | null, string | null];
type Ranges = Record<string, Range>;

export const ADJUST_METRICS = [
  { key: "og", output: "og", label: "OG", places: 3, floor: 1.001 },
  { key: "fg", output: "fg_estimate", label: "FG", places: 3, floor: 1.001 },
  { key: "abv", output: "abv_percent_estimate", label: "ABV", places: 1, floor: 0.1 },
  { key: "ibu", output: "ibu_estimate", label: "IBU", places: 0, floor: 1 },
  { key: "srm", output: "color_srm_estimate", label: "SRM", places: 1, floor: 0.5 },
] as const;
const metricInfo = (metric: AdjustMetric) => ADJUST_METRICS.find((item) => item.key === metric)!;

/** A recipe number as shown next to its slider, e.g. "1.082", "8.2%", "63". */
export function formatMetric(metric: AdjustMetric, value: number, unit: GravityUnit): string {
  if (metric === "og" || metric === "fg") return formatGravity(value, unit);
  return `${value.toFixed(metricInfo(metric).places)}${metric === "abv" ? "%" : ""}`;
}

export type SliderSpan = { min: number; max: number; step: number; band?: { left: number; width: number } };

/** How far a slider reaches: half the style range past each end, and always to the recipe's
 * own number. Without a style, 30% either way. */
export function sliderSpan(metric: AdjustMetric, value: number, range: Range | undefined): SliderSpan {
  const { places, floor } = metricInfo(metric);
  const step = 10 ** -places;
  const known = range && range[0] !== null && range[1] !== null && Number(range[1]) > Number(range[0]);
  const base = metric === "og" || metric === "fg" ? 1 : 0;
  const low = known ? Number(range[0]) : base + (value - base) * 0.7;
  const high = known ? Number(range[1]) : base + (value - base) * 1.3;
  const pad = known ? (high - low) / 2 : 0;
  const round = (n: number, how: (x: number) => number) => Number((how(Number((n / step).toFixed(4))) * step).toFixed(places));
  const min = round(Math.max(floor, Math.min(low - pad, value)), Math.floor);
  const max = Math.max(round(Math.max(high + pad, value), Math.ceil), Number((min + step).toFixed(places)));
  const pct = (n: number) => Math.max(0, Math.min(100, ((n - min) / (max - min)) * 100));
  return { min, max, step, band: known ? { left: pct(low), width: pct(high) - pct(low) } : undefined };
}

/** True when a number is outside the style, so fitting would change something. */
export function outsideStyle(outputs: Record<string, string | null | undefined> | null | undefined, ranges: Ranges | undefined): boolean {
  return ADJUST_METRICS.some(({ key, output }) => {
    const raw = outputs?.[output];
    return ["low", "high"].includes(rangeMark(raw ? Number(raw) : undefined, ranges?.[key]).status);
  });
}

/** Moving the same slider again replaces its last move, so a drag back and forth is one step. */
export function addStep(steps: Step[], step: Step): Step[] {
  return [...(steps.at(-1)?.metric === step.metric ? steps.slice(0, -1) : steps), step];
}

/** True right after fitting to this style, when fitting again would do nothing. */
export function justFitted(last: Step | undefined, style: string): boolean {
  return last?.metric === "fit" && last.style === style;
}

/** What a move did, in sentences: "OG 1.082 to 1.075. All grain down 8.5%." */
export function changeNotes(result: Pick<AdjustResult, "changes" | "problems">, unit: GravityUnit): string[] {
  return [
    ...result.changes.map((change) => {
      const shown = (value: string) => formatMetric(change.metric, Number(value), unit);
      return `${metricInfo(change.metric).label} ${shown(change.before)} to ${shown(change.after)}. ${change.explanation}.`;
    }),
    ...result.problems.map((problem) => `${problem}.`),
  ];
}

type MashRow = { name: string; temp: string; minutes: string };
/** One move in the editor, with what it replaced, so it can be undone. */
export type Move = {
  last: Step;
  notes: string[];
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

/** Every row the sliders changed, first amount to current amount. */
export function amountChanges(before: Record<string, string>[], lines: EditLine[]): { line: EditLine; before: string }[] {
  return lines.flatMap((line) => {
    const first = before.find((amounts) => line.key in amounts)?.[line.key];
    return first === undefined || first === line.amount ? [] : [{ line, before: first }];
  });
}

/** The editor with a style and slider moves already made; nothing is saved by opening it. */
export function editHref(versionId: string, style: string, steps: Step[]): string {
  const query = new URLSearchParams();
  if (style) query.set("style", style);
  if (steps.length) query.set("steps", JSON.stringify(steps));
  return `/recipes/${versionId}/edit${query.size ? `?${query}` : ""}`;
}

export function stepsFromSearch(search: string): Step[] {
  try {
    const steps: unknown = JSON.parse(new URLSearchParams(search).get("steps") ?? "[]");
    return Array.isArray(steps) ? (steps as Step[]) : [];
  } catch {
    return [];
  }
}
