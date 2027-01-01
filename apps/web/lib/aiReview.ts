import { formatGravity, type GravityUnit } from "./gravity";
import type { Checks, CheckStatus } from "./recipe";
import { rangeMark, type RangeMark } from "./recipeDesign";

export type Suggestion = { area: string; change: string; why: string; confidence: "low" | "medium" | "high" };
export type ReviewMessage = { id: string; created_at: string; model: string; question: string; answer: { answer: string; suggestions: Suggestion[] } };
export type Review = {
  id: string;
  created_at: string;
  model: string;
  what_if_style: string | null;
  review: { summary: string; strengths: string[]; suggestions: Suggestion[]; watch_for: string[]; style_change: string[] };
  messages: ReviewMessage[];
};
export type StyleRow = { key: string; label: string; value: string; own: string; asked: string; status: CheckStatus; mark: RangeMark };
export type StyleName = { name: string; code: string; category: string };

const METRICS = [["og", "OG"], ["fg", "FG"], ["abv", "ABV"], ["ibu", "IBU"], ["srm", "SRM"]] as const;

/** A style range in the chosen gravity unit, e.g. "1.065-1.085" or "60-100". */
export function formatStyleRange(key: string, range: [string | null, string | null] | undefined, unit: GravityUnit): string {
  if (!range || range[0] === null || range[1] === null) return "–";
  if (key === "og" || key === "fg") return range.map((end) => formatGravity(end, unit).replace(" °P", "")).join("-");
  return range.map((end) => String(Number(end))).join("-");
}

/** The recipe's numbers against its own style and the asked one, in the chosen gravity unit. */
export function styleRows(own: Checks, asked: Checks, unit: GravityUnit): StyleRow[] {
  return METRICS.flatMap(([key, label]) => {
    const finding = asked.findings.find((item) => item.check === key);
    if (!finding?.value) return [];
    return [{
      key,
      label,
      value: key === "og" || key === "fg" ? formatGravity(finding.value, unit) : finding.value,
      own: formatStyleRange(key, own.style?.ranges?.[key], unit),
      asked: formatStyleRange(key, asked.style?.ranges?.[key], unit),
      status: finding.status,
      mark: rangeMark(Number(finding.value), asked.style?.ranges?.[key]),
    }];
  });
}

export function reviewLabel(review: Review, ownStyle: string | null): string {
  const style = review.what_if_style ? `What if ${review.what_if_style}` : (ownStyle ?? "This recipe");
  const when = new Date(review.created_at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  return `${style}, ${when}`;
}
