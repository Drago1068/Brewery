import { formatGravity, type GravityUnit } from "./gravity";
import { offFlavorLabel, stars } from "./lab";
import { formatTemp } from "./process";
import { formatVolume } from "./recipe";
import type { UnitSystem } from "./settings";

/** One batch's measured results as the compare endpoint returns them. */
export type BatchResult = {
  batch_id: string;
  label: string;
  version_id: string;
  version_number: number;
  brew_date: string | null;
  og: string | null;
  fg: string | null;
  attenuation_percent: string | null;
  abv_percent: string | null;
  fermenter_volume_liters: string | null;
  efficiency_percent: string | null;
  mash_temperature_c: string | null;
  mash_ph: string | null;
  pitch_temperature_c: string | null;
  max_temperature_c: string | null;
  days_to_final_gravity: number | null;
  rating: number | null;
  best_score: number | null;
  target_match: number | null;
  off_flavors: string[];
  review: string | null;
};

export type Change = { area: string; text: string };

export type Comparison = {
  batch: BatchResult;
  other: BatchResult | null;
  other_is_best: boolean;
  this_is_best: boolean;
  recipe_changes: Change[];
  choices: { batch_id: string; label: string; version_number: number; brew_date: string | null; rating: number | null; best_score: number | null }[];
};

export type CompareRow = { label: string; mine: string; other: string; differs: boolean };

const num = (value: string | number | null, places: number, suffix = "") =>
  value === null || value === undefined || value === "" ? "–" : `${Number(value).toFixed(places)}${suffix}`;

/** The rows shown side by side, in brew-day order, skipping rows empty on both sides. */
export function compareRows(mine: BatchResult, other: BatchResult, gravity: GravityUnit, units: UnitSystem): CompareRow[] {
  const rows: [string, (b: BatchResult) => string][] = [
    ["Version", (b) => `v${b.version_number}`],
    ["Brewed", (b) => b.brew_date ?? "–"],
    ["Mash temp", (b) => formatTemp(b.mash_temperature_c, units)],
    ["Mash pH", (b) => num(b.mash_ph, 2)],
    ["OG", (b) => (b.og ? formatGravity(b.og, gravity) : "–")],
    ["Efficiency", (b) => num(b.efficiency_percent, 0, "%")],
    ["Into fermenter", (b) => formatVolume(b.fermenter_volume_liters, units)],
    ["Pitch temp", (b) => formatTemp(b.pitch_temperature_c, units)],
    ["Ferment peak (Tilt)", (b) => formatTemp(b.max_temperature_c, units)],
    ["Days to final gravity", (b) => num(b.days_to_final_gravity, 1)],
    ["FG", (b) => (b.fg ? formatGravity(b.fg, gravity) : "–")],
    ["Attenuation", (b) => num(b.attenuation_percent, 0, "%")],
    ["ABV", (b) => num(b.abv_percent, 1, "%")],
    ["Rating", (b) => stars(b.rating) || "–"],
    ["Best score", (b) => (b.best_score === null ? "–" : `${b.best_score}/50`)],
    ["On target", (b) => (b.target_match === null ? "–" : `${b.target_match}/5`)],
    ["Off-flavors", (b) => (b.off_flavors.length ? b.off_flavors.map(offFlavorLabel).join(", ") : "–")],
  ];
  return rows
    .map(([label, show]) => ({ label, mine: show(mine), other: show(other) }))
    .filter((row) => row.mine !== "–" || row.other !== "–")
    .map((row) => ({ ...row, differs: row.mine !== row.other && row.label !== "Brewed" }));
}
