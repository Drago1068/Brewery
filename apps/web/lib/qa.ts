/** QA tasting panels: true-to-brand and triangle tests on a batch. */

export type QaKind = "true_to_brand" | "triangle";
export type QaResult = "waiting" | "pass" | "fail" | "different" | "same" | "too_few";

export type QaSummary = {
  responses: number;
  off_flavors: Record<string, number>;
  flagged_off_flavors: string[];
  result: QaResult;
  message: string;
  true_to_brand?: number;
  percent?: number | null;
  correct?: number;
  needed?: number | null;
  /** What the tasters who found the odd cup liked better. */
  preferred?: { A: number; B: number; none: number };
};

export type QaPreference = "odd" | "pair" | "none";
export type QaCup = { code: string; sample: "A" | "B" };
export type QaSeat = { seat: number; cups: QaCup[]; odd_code: string; answered?: boolean };

export type QaPanelListed = {
  id: string;
  batch_id: string;
  batch_label: string | null;
  kind: QaKind;
  title: string;
  held_on: string;
  status: "open" | "closed";
  pass_percent: number;
  notes: string | null;
  summary: QaSummary;
};

export type QaResponse = {
  id: string;
  taster: string;
  seat: number | null;
  true_to_brand: boolean | null;
  picked_code: string | null;
  correct: boolean | null;
  preference?: QaPreference | null;
  off_flavors: string[];
  comment: string | null;
};

export type QaBrand = {
  recipe: string | null;
  style: string | null;
  target: { summary: string | null; aroma: string | null; appearance: string | null; flavor: string | null; mouthfeel: string | null; descriptors: string[] } | null;
};

export type QaPanel = QaPanelListed & {
  setup: { sample_a?: string; sample_b?: string; compare_batch_id?: string | null; seats?: QaSeat[] };
  brand: QaBrand | null;
  responses: QaResponse[];
};

export const KIND_LABEL: Record<QaKind, string> = { true_to_brand: "True to brand", triangle: "Triangle test" };

export const RESULT_LABEL: Record<QaResult, string> = {
  waiting: "No answers yet",
  pass: "Pass",
  fail: "Fail",
  different: "Different",
  same: "No difference",
  too_few: "Too few tasters",
};

/** Colour class for a result badge: good, bad or neutral. */
export function resultTone(kind: QaKind, result: QaResult): "ok" | "bad" | "neutral" {
  if (result === "pass") return "ok";
  if (result === "fail") return "bad";
  // A triangle test on a process change hopes for "no difference"; a real difference needs a look.
  if (kind === "triangle" && result === "same") return "ok";
  if (kind === "triangle" && result === "different") return "bad";
  return "neutral";
}

/** The pour sheet: what goes in each coded cup, seat by seat. */
export function pourRows(seats: QaSeat[], sampleA: string, sampleB: string): { seat: number; cups: string; answered: boolean }[] {
  return seats.map((seat) => ({
    seat: seat.seat,
    cups: seat.cups.map((cup) => `${cup.code}: ${cup.sample === "A" ? sampleA : sampleB}`).join(" · "),
    answered: Boolean(seat.answered),
  }));
}

/** The first seat nobody has answered, so the next taster can be sent there. */
export function nextOpenSeat(seats: QaSeat[]): QaSeat | undefined {
  return seats.find((seat) => !seat.answered);
}

/** Off-flavor tally as rows, most mentioned first, with the share of tasters. */
export function offFlavorRows(summary: QaSummary): { key: string; count: number; percent: number; flagged: boolean }[] {
  return Object.entries(summary.off_flavors)
    .sort((a, b) => b[1] - a[1])
    .map(([key, count]) => ({
      key,
      count,
      percent: summary.responses ? Math.round((count * 100) / summary.responses) : 0,
      flagged: summary.flagged_off_flavors.includes(key),
    }));
}

/** "4 liked Batch 12, 2 liked Gold, 1 had no favorite", or nothing when nobody said. */
export function preferenceText(summary: QaSummary, sampleA: string, sampleB: string): string {
  const votes = summary.preferred;
  if (!votes || votes.A + votes.B + votes.none === 0) return "";
  return `Of those who found the odd cup, ${votes.A} liked ${sampleA} better, ${votes.B} liked ${sampleB} better and ${votes.none} had no favorite.`;
}
