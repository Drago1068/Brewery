import { formatGravity, sgToPlato, type GravityUnit } from "./gravity";

export type Batch = {
  id: string;
  recipe_version_id: string;
  label: string;
  brew_date: string | null;
  og: string | null;
  fg: string | null;
  fermenter_volume_liters: string | null;
  packaged_on: string | null;
  notes: string | null;
  packaging?: Packaging | null;
  rating?: number | null;
  review?: string | null;
};
export type Packaging = "keg" | "bottle" | "can" | "other";
export const PACKAGING: { key: Packaging; label: string }[] = [
  { key: "keg", label: "Keg" },
  { key: "bottle", label: "Bottles" },
  { key: "can", label: "Cans" },
  { key: "other", label: "Other" },
];
/** A batch as the list shows it: recipe name plus a summary of its tastings. */
export type ListedBatch = Batch & {
  recipe_name: string | null;
  version_number: number | null;
  tasting_count?: number;
  average_score?: number | null;
  best_score?: number | null;
  last_tasted_on?: string | null;
  awards?: string[];
};
export type BatchSort = "packaged" | "rating" | "score" | "name";

/** Completed batches for the Batches screen, filtered by text and sorted (unrated last). */
export function completedBatches(batches: ListedBatch[], query: string, sort: BatchSort): ListedBatch[] {
  const needle = query.trim().toLowerCase();
  const byNumber = (pick: (b: ListedBatch) => number | null | undefined) => (a: ListedBatch, b: ListedBatch) =>
    (pick(b) ?? -1) - (pick(a) ?? -1);
  const sorters: Record<BatchSort, (a: ListedBatch, b: ListedBatch) => number> = {
    packaged: (a, b) => (b.packaged_on ?? "").localeCompare(a.packaged_on ?? ""),
    rating: byNumber((b) => b.rating),
    score: byNumber((b) => b.best_score),
    name: (a, b) => (a.recipe_name ?? a.label).localeCompare(b.recipe_name ?? b.label),
  };
  return batches
    .filter((batch) => !isActive(batch))
    .filter((batch) => !needle || `${batch.label} ${batch.recipe_name ?? ""} ${batch.review ?? ""}`.toLowerCase().includes(needle))
    .sort(sorters[sort]);
}

/** "★★★★☆" for a 1–5 rating. */
export function stars(rating: number | null | undefined): string {
  if (!rating) return "";
  return "★".repeat(rating) + "☆".repeat(5 - rating);
}
export type TastingSource = "self" | "panel" | "competition";
export type Section = "aroma" | "appearance" | "flavor" | "mouthfeel" | "overall";
export type Tasting = {
  id: string;
  source: TastingSource;
  tasted_on: string;
  taster: string;
  blind: boolean;
  total_score: number | null;
  off_flavors: string[];
  comments: Partial<Record<Section, string>>;
  target_match: number | null;
  competition: string | null;
  place: string | null;
  notes: string | null;
} & Partial<Record<`${Section}_score`, number | null>>;
export type SensoryTarget = { summary: string | null; aroma: string | null; flavor: string | null };
export type BatchDetail = {
  batch: Batch;
  recipe_name: string;
  version_number: number;
  sensory_target: SensoryTarget | null;
  tastings: Tasting[];
  planned_vs_actual?: PlannedVsActual;
};

export type PvaRow = { metric: string; planned: string | null; actual: string | null; difference: string | null; status: "ok" | "warn" | "off" | "missing" };
export type PlannedVsActual = {
  rows: PvaRow[];
  efficiency: { setting_percent: string; implied_percent: string; volume_assumed: boolean; plausible: boolean } | null;
};

/** BJCP scoresheet sections and their maximum points (total 50). */
export const SECTIONS: { key: Section; label: string; max: number }[] = [
  { key: "aroma", label: "Aroma", max: 12 },
  { key: "appearance", label: "Appearance", max: 3 },
  { key: "flavor", label: "Flavor", max: 20 },
  { key: "mouthfeel", label: "Mouthfeel", max: 5 },
  { key: "overall", label: "Overall", max: 10 },
];

export function offFlavorLabel(key: string): string {
  if (key === "dms") return "DMS";
  const words = key.replace("_", " / ").replace("light / struck", "light-struck");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Specific gravity from °Plato (inverse of the API's polynomial, close to 0.001 SG). */
export function platoToSg(plato: number): number {
  return 1 + plato / (258.6 - (plato / 258.2) * 227.1);
}

/** Read a typed gravity in the chosen unit; blank is null, nonsense throws a readable message. */
export function parseGravity(text: string, unit: GravityUnit, label: string): string | null {
  const trimmed = text.trim();
  if (!trimmed) return null;
  const value = Number(trimmed);
  if (!Number.isFinite(value)) throw new Error(`${label} must be a number`);
  const sg = unit === "plato" ? platoToSg(value) : value;
  if (sg < 0.98 || sg > 1.2) {
    throw new Error(unit === "plato" ? `${label} should be between 0 and 45 °P` : `${label} should look like 1.050`);
  }
  return sg.toFixed(4);
}

/** Apparent attenuation and ABV from measured OG and FG. */
export function measuredResults(og: string | null, fg: string | null): { attenuation: number; abv: number } | null {
  if (!og || !fg) return null;
  const o = Number(og);
  const f = Number(fg);
  if (!(o > 1 && f > 0.98 && f < o)) return null;
  return { attenuation: ((o - f) / (o - 1)) * 100, abv: (o - f) * 131.25 };
}

export type TastingDraft = {
  source: TastingSource;
  tasted_on: string;
  taster: string;
  blind: boolean;
  scores: Partial<Record<Section, string>>;
  off_flavors: string[];
  comments: Partial<Record<Section, string>>;
  target_match: string;
  competition: string;
  judge_rank: string;
  place: string;
  notes: string;
};

export function emptyTasting(today: string, taster = ""): TastingDraft {
  return {
    source: "self", tasted_on: today, taster, blind: false, scores: {}, off_flavors: [], comments: {},
    target_match: "", competition: "", judge_rank: "", place: "", notes: "",
  };
}

/** Sum of the entered section scores, or null when none are entered. */
export function draftTotal(draft: TastingDraft): number | null {
  const entered = SECTIONS.map((s) => draft.scores[s.key]).filter((v) => v !== undefined && v !== "");
  return entered.length ? entered.reduce((sum, v) => sum + Number(v), 0) : null;
}

/** Validate a draft and shape it for POST /lab/batches/{id}/tastings. */
export function tastingPayload(draft: TastingDraft): Record<string, unknown> {
  if (!draft.taster.trim()) throw new Error("Who tasted it?");
  if (!draft.tasted_on) throw new Error("Pick the tasting date");
  if (draft.source === "competition" && !draft.competition.trim()) throw new Error("Name the competition");
  const payload: Record<string, unknown> = {
    source: draft.source,
    tasted_on: draft.tasted_on,
    taster: draft.taster.trim(),
    blind: draft.blind,
    off_flavors: draft.off_flavors,
    comments: Object.fromEntries(
      Object.entries(draft.comments).filter(([, text]) => text && text.trim()).map(([key, text]) => [key, text!.trim()]),
    ),
  };
  for (const section of SECTIONS) {
    const raw = draft.scores[section.key];
    if (raw === undefined || raw === "") continue;
    const score = Number(raw);
    if (!Number.isInteger(score) || score < 0 || score > section.max) {
      throw new Error(`${section.label} is scored 0-${section.max}`);
    }
    payload[`${section.key}_score`] = score;
  }
  if (draft.target_match) payload.target_match = Number(draft.target_match);
  for (const key of ["competition", "judge_rank", "place", "notes"] as const) {
    if (draft[key].trim()) payload[key] = draft[key].trim();
  }
  return payload;
}

export type Descriptor = { name: string; intensity: number };
export type SensoryTargetFull = SensoryTarget & {
  appearance: string | null;
  mouthfeel: string | null;
  descriptors: Descriptor[];
};

/** "citrus 4, stone fruit 3, pine" -> descriptors; a missing intensity means 3 (moderate). */
export function parseDescriptors(text: string): Descriptor[] {
  return text
    .split(/[,\n]/)
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => {
      const match = part.match(/^(.*?)\s+([0-5])$/);
      const name = (match ? match[1] : part).trim();
      if (name.length > 80) throw new Error(`"${name.slice(0, 20)}…" is too long for a descriptor`);
      return { name, intensity: match ? Number(match[2]) : 3 };
    })
    .slice(0, 40);
}

export function formatDescriptors(descriptors: Descriptor[]): string {
  return descriptors.map((d) => `${d.name} ${d.intensity}`).join(", ");
}

export type Reading = {
  id: string;
  taken_at: string;
  gravity: string | null;
  temperature_c: string | null;
  /** "tilt", or "manual" when typed in by hand. */
  source?: string;
  device: string | null;
};

export const cToF = (c: number) => c * 1.8 + 32;

/** Latest reading, the gravity drop over the last 24 h, and whether gravity has held
 * within 0.001 for the last 48 h (the usual "fermentation looks done" sign). */
export function readingTrend(readings: Reading[]) {
  const withGravity = readings.filter((r) => r.gravity !== null);
  const latest = readings[readings.length - 1];
  if (!withGravity.length) return { latest, drop24h: null as number | null, stable: false };
  const last = withGravity[withGravity.length - 1];
  const lastTime = Date.parse(last.taken_at);
  const since = (hours: number) => withGravity.filter((r) => Date.parse(r.taken_at) >= lastTime - hours * 3600_000);
  const day = since(24);
  const drop24h = day.length > 1 ? Number(day[0].gravity) - Number(last.gravity) : null;
  const twoDays = since(48);
  const spansTwoDays = Date.parse(withGravity[0].taken_at) <= lastTime - 47 * 3600_000;
  const values = twoDays.map((r) => Number(r.gravity));
  const stable = spansTwoDays && values.length > 1 && Math.max(...values) - Math.min(...values) <= 0.001;
  return { latest, drop24h, stable };
}

/** SVG polyline points for a series scaled into a width x height box. */
export function chartPoints(
  readings: Reading[],
  pick: (r: Reading) => number | null,
  width: number,
  height: number,
): string {
  const points = readings
    .map((r) => ({ t: Date.parse(r.taken_at), v: pick(r) }))
    .filter((p): p is { t: number; v: number } => p.v !== null && Number.isFinite(p.v));
  if (points.length < 2) return "";
  const [t0, t1] = [points[0].t, points[points.length - 1].t];
  const values = points.map((p) => p.v);
  const [lo, hi] = [Math.min(...values), Math.max(...values)];
  const x = (t: number) => (t1 === t0 ? 0 : ((t - t0) / (t1 - t0)) * width);
  const y = (v: number) => (hi === lo ? height / 2 : height - ((v - lo) / (hi - lo)) * height);
  return points.map((p) => `${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");
}


const LITERS_PER_GALLON = 3.785411784;

/** One planned-vs-actual row as display strings, in the chosen gravity unit and US volume. */
export function pvaDisplay(row: PvaRow, unit: GravityUnit): { label: string; planned: string; actual: string; difference: string } {
  const num = (v: string | null) => (v === null ? null : Number(v));
  const [p, a, d] = [num(row.planned), num(row.actual), num(row.difference)];
  const dash = "-";
  switch (row.metric) {
    case "og":
    case "fg":
    case "preboil_gravity": {
      const label = row.metric === "preboil_gravity" ? "Pre-boil gravity" : row.metric.toUpperCase();
      const g = (v: number | null) => (v === null ? dash : formatGravity(v, unit));
      const diff = d === null ? dash : unit === "plato" && p !== null && a !== null
        ? `${(sgToPlato(a) - sgToPlato(p)) >= 0 ? "+" : ""}${(sgToPlato(a) - sgToPlato(p)).toFixed(1)} °P`
        : `${d >= 0 ? "+" : ""}${(d * 1000).toFixed(1)} pts`;
      return { label, planned: g(p), actual: g(a), difference: diff };
    }
    case "attenuation_percent":
    case "abv_percent": {
      const pct = (v: number | null) => (v === null ? dash : `${v.toFixed(1)}%`);
      return {
        label: row.metric === "abv_percent" ? "ABV" : "Attenuation",
        planned: pct(p), actual: pct(a), difference: d === null ? dash : `${d >= 0 ? "+" : ""}${d.toFixed(1)}`,
      };
    }
    case "volume_liters":
    case "preboil_volume_liters": {
      const gal = (v: number | null) => (v === null ? dash : `${(v / LITERS_PER_GALLON).toFixed(1)} gal`);
      return { label: row.metric === "volume_liters" ? "Into fermenter" : "Pre-boil volume", planned: gal(p), actual: gal(a), difference: d === null ? dash : `${d >= 0 ? "+" : ""}${(d * 100).toFixed(0)}%` };
    }
    default:
      return { label: row.metric, planned: row.planned ?? dash, actual: row.actual ?? dash, difference: row.difference ?? dash };
  }
}

/** A batch is "active" until it is packaged (Brewfather: Planning, Brewing, Fermenting, then Completed). */
export function isActive(batch: Pick<Batch, "packaged_on">): boolean {
  return !batch.packaged_on;
}
