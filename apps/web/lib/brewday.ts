import { formatGravity, type GravityUnit } from "./gravity";
import { parseGravity } from "./lab";

export type BrewReading = {
  key: string;
  label: string;
  unit: "SG" | "L" | "C" | "pH";
  planned: string | null;
  value: string | null;
};

export type BrewStep = {
  key: string;
  section: string;
  title: string;
  detail: string;
  items: string[];
  minutes: number | null;
  at_minutes_left: number | null;
  reading: BrewReading | null;
  started_at: string | null;
  done_at: string | null;
};

export type BrewChecklist = { batch_id: string; label: string; steps: BrewStep[] };

const LITERS_PER_GALLON = 3.785411784;

/** What the brewer types in: °F, gallons, SG or °Plato, pH. */
export function inputUnit(reading: BrewReading, gravity: GravityUnit): string {
  switch (reading.unit) {
    case "C": return "°F";
    case "L": return "gal";
    case "SG": return gravity === "plato" ? "°P" : "SG";
    default: return "pH";
  }
}

/** A stored reading (SG, liters, °C, pH) shown in the brewer's units. */
export function showReading(value: string | null, unit: BrewReading["unit"], gravity: GravityUnit): string {
  if (value === null || value === "") return "-";
  const n = Number(value);
  if (!Number.isFinite(n)) return "-";
  switch (unit) {
    case "C": return `${((n * 9) / 5 + 32).toFixed(0)}°F`;
    case "L": return `${(n / LITERS_PER_GALLON).toFixed(1)} gal`;
    case "SG": return formatGravity(n, gravity);
    default: return n.toFixed(2);
  }
}

/** Typed text in the brewer's units to the API's units. Throws a readable message. */
export function toApiValue(text: string, reading: BrewReading, gravity: GravityUnit): string {
  const trimmed = text.trim();
  if (!trimmed) throw new Error("Enter a number");
  if (reading.unit === "SG") return parseGravity(trimmed, gravity, reading.label) as string;
  const n = Number(trimmed);
  if (!Number.isFinite(n)) throw new Error(`${reading.label} must be a number`);
  if (reading.unit === "C") return (((n - 32) * 5) / 9).toFixed(2);
  if (reading.unit === "L") return (n * LITERS_PER_GALLON).toFixed(3);
  return n.toFixed(2);
}

/** Seconds left on a timed step, or null when it has no running timer. */
export function secondsLeft(step: BrewStep, now: number): number | null {
  if (!step.minutes || !step.started_at || step.done_at) return null;
  const end = Date.parse(step.started_at) + step.minutes * 60_000;
  return Math.round((end - now) / 1000);
}

/** Boil additions: seconds until each is due, counted from when the boil started. */
export function secondsUntilAddition(step: BrewStep, boil: BrewStep | undefined, now: number): number | null {
  if (step.at_minutes_left === null || !boil?.started_at || !boil.minutes) return null;
  const due = Date.parse(boil.started_at) + (boil.minutes - step.at_minutes_left) * 60_000;
  return Math.round((due - now) / 1000);
}

export function clock(seconds: number): string {
  const sign = seconds < 0 ? "-" : "";
  const s = Math.abs(seconds);
  const m = Math.floor(s / 60);
  return `${sign}${m}:${String(s % 60).padStart(2, "0")}`;
}

/** The first step not yet done. */
export function nextStep(steps: BrewStep[]): BrewStep | undefined {
  return steps.find((s) => !s.done_at && s.section !== "Later");
}
