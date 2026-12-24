import { formatGravity, type GravityUnit } from "./gravity";
import { parseGravity, type PlannedVsActual } from "./lab";
import { formatTemp, tempInput, tempLabel, tempToC } from "./process";
import { formatVolume } from "./recipe";
import type { UnitSystem } from "./settings";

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
  | "strike_temperature_c"
  | "mash_gravity"
  | "postboil_volume_liters"
  | "fg"
  | "mash_temperature_c"
  | "mash_ph"
  | "preboil_volume_liters"
  | "preboil_gravity"
  | "og"
  | "fermenter_volume_liters"
  | "pitch_temperature_c";
export type Step = {
  key: string;
  phase: "prep" | "mash" | "boil" | "chill" | "later" | "extra";
  title: string;
  items?: StepItem[];
  timer_minutes?: number | null;
  temperature_c?: string | null;
  volume_liters?: string | null;
  planned_volume_liters?: string | null;
  boil_minute?: number | null;
  is_boil?: boolean;
  /** Offered because the recipe doesn't have it (mash out); skipping it is fine. */
  optional?: boolean;
  measure?: EntryKey[];
};
export type MashReading = { step: string; at: string; temperature_c: string };
export type ExtraTimer = { name: string; minutes: number };
export type BrewNote = { at: string; text: string };
export type Progress = {
  done: Record<string, string>;
  timers: Record<string, string>;
  /** When a timer was paused; resuming moves its start by the time it stood still. */
  paused: Record<string, string>;
  readings: Record<string, MashReading>;
  extra: Record<string, ExtraTimer>;
  notes: Record<string, BrewNote>;
  entries: Partial<Record<EntryKey, string>>;
};
export type BrewDay = {
  batch_id: string;
  recipe_version_id: string;
  label: string;
  recipe_name: string;
  version_number: number;
  steps: Step[];
  planned: {
    strike_liters: string | null;
    strike_temperature_c: string | null;
    preboil_volume_liters: string | null;
    postboil_volume_liters: string | null;
    fermenter_volume_liters: string | null;
    mash_ph: string | null;
    boil_minutes: number;
  };
  /** One of two fermenters filled on the same brew day. */
  split?: { second: boolean; other_batch_id: string; other_label: string } | null;
  progress: Progress;
  planned_vs_actual: PlannedVsActual;
};
/** A change to send: null clears a key (untick, stop a timer, remove a reading). */
export type BrewDayChange = {
  done?: Record<string, string | null>;
  timers?: Record<string, string | null>;
  paused?: Record<string, string | null>;
  readings?: Record<string, MashReading | null>;
  extra?: Record<string, ExtraTimer | null>;
  notes?: Record<string, BrewNote | null>;
  entries?: Partial<Record<EntryKey, string | null>>;
};

const LITERS_PER_GAL = 3.785411784;
const GRAMS_PER_LB = 453.59237;
const GRAMS_PER_OZ = 28.349523125;

/** How this device shows readings. `temps` is separate: "us" is °F, "metric" is °C. */
export type Units = { gravity: GravityUnit; volumes: UnitSystem; temps: UnitSystem };
export const US_UNITS: Units = { gravity: "sg", volumes: "us", temps: "us" };

const ENTRY_LABELS: Record<EntryKey, string> = {
  strike_temperature_c: "Strike water temp",
  mash_temperature_c: "Mash temp",
  mash_ph: "Mash pH",
  mash_gravity: "Mash gravity",
  preboil_volume_liters: "Pre-boil volume",
  preboil_gravity: "Pre-boil gravity",
  postboil_volume_liters: "Post-boil volume",
  og: "OG",
  fermenter_volume_liters: "Into fermenter",
  pitch_temperature_c: "Pitch temp",
  fg: "FG",
};
const GRAVITIES = new Set<EntryKey>(["mash_gravity", "preboil_gravity", "og", "fg"]);

export function entryLabel(key: EntryKey, units: Units): string {
  const name = ENTRY_LABELS[key];
  if (GRAVITIES.has(key)) return `${name} (${units.gravity === "plato" ? "°P" : "SG"})`;
  if (key.endsWith("_liters")) return `${name} (${units.volumes === "metric" ? "L" : "gal"})`;
  if (key.endsWith("_c")) return `${name} (${tempLabel(units.temps)})`;
  return name;
}

/** Which tab of the brew-day screen a step belongs to (BeerSmith's sections). */
export type Tab = "design" | "starter" | "water" | "mash" | "boil" | "ferment" | "timer" | "results";
export function stepTab(step: Pick<Step, "key" | "phase">): Tab {
  if (step.phase === "prep") return "water";
  if (step.phase === "mash") return "mash";
  if (step.phase === "later" || step.key === "pitch") return "ferment";
  return "boil";
}
/** The tab to open on: where the first step still to do is. */
export function currentTab(steps: Step[], progress: Progress): Tab {
  const next = steps.find((s) => !s.optional && !progress.done[s.key]);
  return next ? stepTab(next) : "results";
}

export const cToF = (c: number | string) => Number(c) * 1.8 + 32;
export const gallons = (liters: number | string) => `${(Number(liters) / LITERS_PER_GAL).toFixed(1)} gal`;

/** Amount and name in the brewer's units. US amounts are the same as the calendar alarms use. */
export function formatItem(item: StepItem, units: Units = US_UNITS): string {
  const value = Number(item.amount);
  let amount = `${Number(value.toFixed(2))}`;
  // Salts and acids are weighed and measured small, whatever the units.
  if (item.unit === "g" && item.category === "WATER_ADDITION") amount = `${value.toFixed(1)} g`;
  else if (item.unit === "L" && value < 0.5) amount = `${(value * 1000).toFixed(0)} mL`;
  else if (units.volumes === "metric" && item.unit === "g") amount = value >= 1000 ? `${(value / 1000).toFixed(2)} kg` : `${value.toFixed(value < 10 ? 1 : 0)} g`;
  else if (units.volumes === "metric" && item.unit === "L") amount = formatVolume(value, "metric");
  else if (item.unit === "g") amount = value >= GRAMS_PER_LB ? `${(value / GRAMS_PER_LB).toFixed(2)} lb` : `${(value / GRAMS_PER_OZ).toFixed(2)} oz`;
  else if (item.unit === "L") amount = gallons(value);
  else if (item.unit === "each") amount = `${amount} pkg`;
  let when = "";
  if (item.use_stage === "WHIRLPOOL") {
    const temp = item.whirlpool_temperature_c ? ` at ${formatTemp(item.whirlpool_temperature_c, units.temps)}` : "";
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

/** The moment a timer reads from: now, or when it was paused. */
export function timerNow(progress: Progress, key: string, now: number): number {
  const paused = progress.timers[key] ? progress.paused[key] : undefined;
  return paused ? Date.parse(paused) : now;
}
/** Seconds left on a started timer, standing still while it is paused; null when not started. */
export function timerLeft(step: Step, progress: Progress, now: number): number | null {
  const started = progress.timers[step.key];
  if (!started || !step.timer_minutes) return null;
  return secondsLeft(started, step.timer_minutes, timerNow(progress, step.key, now));
}
export const startTimer = (key: string, now = Date.now()): BrewDayChange => ({ timers: { [key]: new Date(now).toISOString() }, paused: { [key]: null } });
export const stopTimer = (key: string): BrewDayChange => ({ timers: { [key]: null }, paused: { [key]: null } });
export const pauseTimer = (key: string, now = Date.now()): BrewDayChange => ({ paused: { [key]: new Date(now).toISOString() } });
export function resumeTimer(key: string, progress: Progress, now = Date.now()): BrewDayChange {
  const stood = Math.max(0, now - Date.parse(progress.paused[key]));
  return { timers: { [key]: new Date(Date.parse(progress.timers[key]) + stood).toISOString() }, paused: { [key]: null } };
}
/** Add (or with a negative number take off) minutes on a started timer. */
export function addMinutes(key: string, progress: Progress, minutes: number): BrewDayChange {
  return { timers: { [key]: new Date(Date.parse(progress.timers[key]) + minutes * 60_000).toISOString() } };
}

/** Timers the brewer added, shaped like steps so alarms and clocks treat them alike. */
export function extraSteps(progress: Progress): Step[] {
  return Object.entries(progress.extra).map(([key, timer]) => ({ key, phase: "extra", title: timer.name, timer_minutes: timer.minutes }));
}

export function readingsFor(progress: Progress, step: string): [string, MashReading][] {
  return Object.entries(progress.readings)
    .filter(([, reading]) => reading.step === step)
    .sort((a, b) => a[1].at.localeCompare(b[1].at));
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
    result[step.key] = secondsLeft(started, boil.timer_minutes - step.boil_minute, timerNow(progress, boil.key, now));
  }
  return result;
}

/** Keys that need the brewer now: run-out timers and due additions not yet ticked. */
export function alarms(steps: Step[], progress: Progress, now: number): string[] {
  const due = Object.entries(additionCountdowns(steps, progress, now))
    .filter(([key, left]) => left <= 0 && !progress.done[key])
    .map(([key]) => key);
  const timers = steps
    .filter((s) => !progress.done[s.key])
    .filter((s) => (timerLeft(s, progress, now) ?? 1) <= 0)
    .map((s) => s.key);
  return [...timers, ...due];
}

/** A gravity in either scale, whichever is on: 13.8 can only be °P and 1.056 only SG,
 * so a number read off an EasyDens or a hydrometer goes in as shown. */
function parseAnyGravity(text: string, unit: GravityUnit, label: string): string | null {
  const value = Number(text);
  if (unit === "sg" && value > 1.2) return parseGravity(text, "plato", label);
  if (unit === "plato" && /^(0\.9|1\.[01])\d{2,}$/.test(text)) return parseGravity(text, "sg", label);
  return parseGravity(text, unit, label);
}

/** Typed reading -> the API's units (SG, liters, °C); blank is null; nonsense throws. */
export function parseEntry(key: EntryKey, text: string, units: Units): string | null {
  const trimmed = text.trim().replace(",", ".");
  if (!trimmed) return null;
  const label = ENTRY_LABELS[key];
  if (GRAVITIES.has(key)) return parseAnyGravity(trimmed, units.gravity, label);
  const value = Number(trimmed);
  if (!Number.isFinite(value)) throw new Error(`${label} must be a number`);
  if (key === "mash_ph") return value.toFixed(2);
  if (key.endsWith("_liters")) return (units.volumes === "metric" ? value : value * LITERS_PER_GAL).toFixed(3);
  return tempToC(trimmed, units.temps);
}

/** Stored reading -> what to show in the input, in the brewer's units. */
export function entryText(key: EntryKey, value: string | undefined | null, units: Units): string {
  if (value === undefined || value === null) return "";
  const n = Number(value);
  if (GRAVITIES.has(key)) return formatGravity(n, units.gravity).replace(" °P", "");
  if (key === "mash_ph") return n.toFixed(2);
  if (key.endsWith("_liters")) return (units.volumes === "metric" ? n : n / LITERS_PER_GAL).toFixed(2);
  return tempInput(value, units.temps);
}

const SECTIONS = ["done", "timers", "paused", "entries", "readings", "extra", "notes"] as const;

/** Merge a change into progress, the same way the API does. */
export function applyChange(progress: Progress, change: BrewDayChange): Progress {
  const next = { ...progress };
  for (const section of SECTIONS) {
    const target: Record<string, unknown> = { ...progress[section] };
    for (const [key, value] of Object.entries(change[section] ?? {})) {
      if (value === null) delete target[key];
      else target[key] = value;
    }
    (next as Record<string, unknown>)[section] = target;
  }
  return next;
}

/** Fold a newer change into one still waiting to be sent. */
export function mergeChanges(a: BrewDayChange, b: BrewDayChange): BrewDayChange {
  return Object.fromEntries(SECTIONS.map((section) => [section, { ...a[section], ...b[section] }])) as BrewDayChange;
}

export const NO_PROGRESS: Progress = { done: {}, timers: {}, paused: {}, entries: {}, readings: {}, extra: {}, notes: {} };

/** A short id for a reading, note or added timer. (randomUUID needs https, which the NAS doesn't have.) */
export function newKey(): string {
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
}

/** Quick picks on the Timer tab, for steps that depend on the beer being brewed. */
export const TIMER_PRESETS: ExtraTimer[] = [
  { name: "Protein rest", minutes: 15 },
  { name: "Vorlauf", minutes: 10 },
  { name: "Sparge", minutes: 45 },
  { name: "Decoction boil", minutes: 15 },
  { name: "Hop stand", minutes: 20 },
  { name: "Trub settle", minutes: 15 },
  { name: "Rehydrate yeast", minutes: 15 },
  { name: "Kettle sour", minutes: 1440 },
];
