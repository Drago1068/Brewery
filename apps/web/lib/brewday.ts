import { formatGravity, type GravityUnit } from "./gravity";
import { parseGravity, type PlannedVsActual } from "./lab";

export type StepItem = {
  name: string;
  category: string | null;
  amount: string;
  unit: "g" | "L" | "each" | string;
  use_stage: string;
  minutes: number | null;
  whirlpool_temperature_c: string | null;
};
export type EntryKey =
  | "mash_temperature_c"
  | "mash_ph"
  | "preboil_volume_liters"
  | "preboil_gravity"
  | "og"
  | "fermenter_volume_liters"
  | "pitch_temperature_c";
export type Step = {
  key: string;
  phase: "prep" | "mash" | "boil" | "chill" | "later";
  title: string;
  items?: StepItem[];
  timer_minutes?: number | null;
  temperature_c?: string | null;
  volume_liters?: string | null;
  planned_volume_liters?: string | null;
  boil_minute?: number | null;
  is_boil?: boolean;
  measure?: EntryKey[];
};
export type Progress = {
  done: Record<string, string>;
  timers: Record<string, string>;
  entries: Partial<Record<EntryKey, string>>;
};
export type BrewDay = {
  batch_id: string;
  label: string;
  recipe_name: string;
  version_number: number;
  steps: Step[];
  planned: { mash_ph: string | null; boil_minutes: number };
  progress: Progress;
  planned_vs_actual: PlannedVsActual;
};
/** A change to send: null clears a key (untick, stop a timer, remove a reading). */
export type BrewDayChange = {
  done?: Record<string, string | null>;
  timers?: Record<string, string | null>;
  entries?: Partial<Record<EntryKey, string | null>>;
};

const LITERS_PER_GAL = 3.785411784;
const GRAMS_PER_LB = 453.59237;
const GRAMS_PER_OZ = 28.349523125;

export const PHASES: { key: Step["phase"]; label: string }[] = [
  { key: "prep", label: "Prep" },
  { key: "mash", label: "Mash and lauter" },
  { key: "boil", label: "Boil" },
  { key: "chill", label: "Chill and pitch" },
  { key: "later", label: "Later" },
];

export const ENTRY_LABELS: Record<EntryKey, string> = {
  mash_temperature_c: "Mash temp (°F)",
  mash_ph: "Mash pH",
  preboil_volume_liters: "Pre-boil volume (gal)",
  preboil_gravity: "Pre-boil gravity",
  og: "OG",
  fermenter_volume_liters: "Into fermenter (gal)",
  pitch_temperature_c: "Pitch temp (°F)",
};

export const cToF = (c: number | string) => Number(c) * 1.8 + 32;
export const fToC = (f: number) => (f - 32) / 1.8;
export const gallons = (liters: number | string) => `${(Number(liters) / LITERS_PER_GAL).toFixed(1)} gal`;

export function formatItem(item: StepItem): string {
  const value = Number(item.amount);
  let amount = `${value}`;
  if (item.unit === "g") amount = value >= GRAMS_PER_LB ? `${(value / GRAMS_PER_LB).toFixed(2)} lb` : `${(value / GRAMS_PER_OZ).toFixed(2)} oz`;
  else if (item.unit === "L") amount = gallons(value);
  else if (item.unit === "each") amount = `${value} pkg`;
  let when = "";
  if (item.use_stage === "WHIRLPOOL") {
    const temp = item.whirlpool_temperature_c ? ` at ${Math.round(cToF(item.whirlpool_temperature_c))}°F` : "";
    when = `${temp}${item.minutes ? `, ${item.minutes} min` : ""}`;
  } else if (item.use_stage === "DRY_HOP" && item.minutes) {
    when = `, ${Math.round(item.minutes / 1440)} days`;
  }
  return `${amount} ${item.name}${when}`;
}

/** Seconds left on a timer started at `startedAt` (negative once it has run out). */
export function secondsLeft(startedAt: string, minutes: number, now: number): number {
  return Math.round((Date.parse(startedAt) + minutes * 60_000 - now) / 1000);
}

export function formatClock(seconds: number): string {
  const sign = seconds < 0 ? "+" : "";
  const s = Math.abs(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const rest = String(s % 60).padStart(2, "0");
  return h ? `${sign}${h}:${String(m).padStart(2, "0")}:${rest}` : `${sign}${m}:${rest}`;
}

/** For each timed boil addition: seconds until it is due (<= 0 means add it now). */
export function additionCountdowns(steps: Step[], progress: Progress, now: number): Record<string, number> {
  const boil = steps.find((s) => s.is_boil);
  const started = boil ? progress.timers[boil.key] : undefined;
  if (!boil || !started || !boil.timer_minutes) return {};
  const result: Record<string, number> = {};
  for (const step of steps) {
    if (step.phase !== "boil" || step.boil_minute === undefined || step.boil_minute === null) continue;
    result[step.key] = secondsLeft(started, boil.timer_minutes - step.boil_minute, now);
  }
  return result;
}

/** Keys that need the brewer now: run-out timers and due additions not yet ticked. */
export function alarms(steps: Step[], progress: Progress, now: number): string[] {
  const due = Object.entries(additionCountdowns(steps, progress, now))
    .filter(([key, left]) => left <= 0 && !progress.done[key])
    .map(([key]) => key);
  const timers = steps
    .filter((s) => s.timer_minutes && progress.timers[s.key] && !progress.done[s.key])
    .filter((s) => secondsLeft(progress.timers[s.key], s.timer_minutes!, now) <= 0)
    .map((s) => s.key);
  return [...timers, ...due];
}

/** Typed reading -> the API's units (SG, liters, °C); blank is null; nonsense throws. */
export function parseEntry(key: EntryKey, text: string, unit: GravityUnit): string | null {
  const trimmed = text.trim();
  if (!trimmed) return null;
  if (key === "og" || key === "preboil_gravity") return parseGravity(trimmed, unit, ENTRY_LABELS[key]);
  const value = Number(trimmed);
  if (!Number.isFinite(value)) throw new Error(`${ENTRY_LABELS[key]} must be a number`);
  if (key === "mash_ph") return value.toFixed(2);
  if (key.endsWith("_liters")) return (value * LITERS_PER_GAL).toFixed(3);
  return fToC(value).toFixed(2);
}

/** Stored reading -> what to show in the input, in the brewer's units. */
export function entryText(key: EntryKey, value: string | undefined, unit: GravityUnit): string {
  if (value === undefined || value === null) return "";
  const n = Number(value);
  if (key === "og" || key === "preboil_gravity") return formatGravity(n, unit).replace(" °P", "");
  if (key === "mash_ph") return n.toFixed(2);
  if (key.endsWith("_liters")) return (n / LITERS_PER_GAL).toFixed(2);
  return cToF(n).toFixed(1);
}

/** Merge a change into progress, the same way the API does. */
export function applyChange(progress: Progress, change: BrewDayChange): Progress {
  const next: Progress = { done: { ...progress.done }, timers: { ...progress.timers }, entries: { ...progress.entries } };
  for (const section of ["done", "timers", "entries"] as const) {
    for (const [key, value] of Object.entries(change[section] ?? {})) {
      const target = next[section] as Record<string, string>;
      if (value === null) delete target[key];
      else target[key] = value as string;
    }
  }
  return next;
}

/** Fold a newer change into one still waiting to be sent. */
export function mergeChanges(a: BrewDayChange, b: BrewDayChange): BrewDayChange {
  return {
    done: { ...a.done, ...b.done },
    timers: { ...a.timers, ...b.timers },
    entries: { ...a.entries, ...b.entries },
  };
}
