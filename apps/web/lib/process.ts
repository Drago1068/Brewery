/** Recipe process sections (BeerSmith's Mash, Fermentation, Carbonation, Starter and
 * Water tabs): types, presets and the calculations shown from the stored inputs. */
import type { UnitSystem } from "@/lib/settings";

export type MashStep = { name: string; temperature_c: string | null; minutes: number | null };
export type FermentationStep = { name: string; days: string; temperature_c: string; end_temperature_c?: string | null };
export type Fermentation = { profile: string | null; steps: FermentationStep[] };
export type CarbonationMethod = "keg" | "bottle" | "keg_primed";
export type Primer = "corn_sugar" | "table_sugar" | "dme" | "honey";
export type Carbonation = { method: CarbonationMethod; volumes: string; temperature_c: string; primer: Primer | null };
export type YeastStarter = {
  yeast_form: "liquid" | "dry";
  packs: string;
  cells_per_pack_billion: string;
  package_date: string | null;
  pitch_rate: string;
  use_starter: boolean;
  starter_liters: string;
  starter_gravity: string;
  stir_plate: boolean;
};
export type Ion = "calcium" | "magnesium" | "sodium" | "sulfate" | "chloride" | "bicarbonate";
export type Ions = Partial<Record<Ion, string | number | null>>;
export type Water = { profile_name: string | null; target: Ions; source_name: string | null; source: Ions | null };
export type Process = {
  equipment: { id: string; name: string } | null;
  target_carbonation_volumes: string | null;
  mash: { ph: string | null; steps: MashStep[] };
  fermentation: Fermentation | null;
  carbonation: Carbonation | null;
  yeast_starter: YeastStarter | null;
  water: Water | null;
};

export const IONS: { key: Ion; label: string }[] = [
  { key: "calcium", label: "Ca" },
  { key: "magnesium", label: "Mg" },
  { key: "sodium", label: "Na" },
  { key: "sulfate", label: "SO₄" },
  { key: "chloride", label: "Cl" },
  { key: "bicarbonate", label: "HCO₃" },
];

// ---------- units ----------
export const cToF = (c: number) => c * 1.8 + 32;
export const fToC = (f: number) => (f - 32) / 1.8;
export function tempLabel(system: UnitSystem) {
  return system === "metric" ? "°C" : "°F";
}
/** A stored °C value shown in the chosen units, e.g. "152°F". */
export function formatTemp(c: string | number | null | undefined, system: UnitSystem, places = 0): string {
  const value = Number(c);
  if (c === null || c === undefined || c === "" || !Number.isFinite(value)) return "–";
  return `${(system === "metric" ? value : cToF(value)).toFixed(places)}${tempLabel(system)}`;
}
/** For an input box: the stored °C as a number in display units. */
export function tempInput(c: string | number | null | undefined, system: UnitSystem): string {
  const value = Number(c);
  if (c === null || c === undefined || c === "" || !Number.isFinite(value)) return "";
  return String(Math.round((system === "metric" ? value : cToF(value)) * 10) / 10);
}
/** Input box (display units) back to °C as a string, or null when not a number. */
export function tempToC(text: string, system: UnitSystem): string | null {
  const value = Number(text);
  if (text.trim() === "" || !Number.isFinite(value)) return null;
  return (Math.round((system === "metric" ? value : fToC(value)) * 100) / 100).toString();
}

// ---------- color ----------
/** SRM to a display color (the common Daniels/BeerSmith-style SRM chart, 1-40). */
const SRM_HEX = [
  "#FFE699", "#FFD878", "#FFCA5A", "#FFBF42", "#FBB123", "#F8A600", "#F39C00", "#EA8F00", "#E58500", "#DE7C00",
  "#D77200", "#CF6900", "#CB6200", "#C35900", "#BB5100", "#B54C00", "#B04500", "#A63E00", "#A13700", "#9B3200",
  "#952D00", "#8E2900", "#882300", "#821E00", "#7B1A00", "#771900", "#701400", "#6A0E00", "#660D00", "#5E0B00",
  "#5A0A02", "#600903", "#520907", "#4C0505", "#470606", "#440607", "#3F0708", "#3B0607", "#3A070B", "#36080A",
];
export function srmToHex(srm: string | number | null | undefined): string | null {
  const value = Number(srm);
  if (srm === null || srm === undefined || srm === "" || !Number.isFinite(value)) return null;
  const index = Math.min(SRM_HEX.length, Math.max(1, Math.round(value))) - 1;
  return SRM_HEX[index];
}

// ---------- gravity ----------
export function platoFromSg(sg: number): number {
  return -616.868 + 1111.14 * sg - 630.272 * sg ** 2 + 135.997 * sg ** 3;
}

// ---------- carbonation ----------
/** CO₂ already dissolved in beer that finished at `tempF` (°F). */
export function residualCo2(tempF: number): number {
  return 3.0378 - 0.050062 * tempF + 0.00026555 * tempF ** 2;
}
/** Regulator pressure (psi) to reach `volumes` at `tempF` (standard carbonation chart fit). */
export function kegPsi(volumes: number, tempF: number): number {
  const psi =
    -16.6999 - 0.0101059 * tempF + 0.00116512 * tempF ** 2 + 0.173354 * tempF * volumes + 4.24267 * volumes - 0.0684226 * volumes ** 2;
  return Math.max(0, psi);
}
export const PRIMERS: { key: Primer; label: string; factor: number }[] = [
  { key: "corn_sugar", label: "Corn sugar", factor: 1 },
  { key: "table_sugar", label: "Table sugar", factor: 0.91 },
  { key: "dme", label: "Dry malt extract", factor: 1.43 },
  { key: "honey", label: "Honey", factor: 1.18 },
];
/** Grams of primer for `liters` of beer to reach `volumes`; the beer's warmest temp after fermentation is `tempF`. */
export function primingGrams(liters: number, volumes: number, tempF: number, primer: Primer = "corn_sugar"): number {
  const needed = Math.max(0, volumes - residualCo2(tempF));
  const factor = PRIMERS.find((p) => p.key === primer)?.factor ?? 1;
  return 15.195 * (liters / 3.785411784) * needed * factor;
}

// ---------- yeast ----------
/** Liquid yeast loses about 0.7% viability per day from packaging (Mr Malty); dry is taken as 100%. */
export function viability(form: "liquid" | "dry", packageDate: string | null, today = new Date()): number {
  if (form === "dry" || !packageDate) return form === "dry" ? 1 : 0.97;
  const days = (today.getTime() - new Date(`${packageDate}T00:00:00`).getTime()) / 86400000;
  return Math.max(0, Math.min(1, (100 - 0.7 * Math.max(0, days)) / 100));
}
/** Billion cells needed: pitch rate (million cells / mL / °P) × wort mL × °P. */
export function cellsNeeded(batchLiters: number, og: number, pitchRate: number): number {
  return (pitchRate * batchLiters * 1000 * platoFromSg(og)) / 1000;
}
/** New cells grown in a starter: Braukaiser's stir-plate model (growth per gram of
 * extract falls as the inoculation rate rises). Without a stir plate half that, as a rough estimate. */
export function starterGrowth(cells: number, liters: number, gravity: number, stirPlate: boolean): number {
  if (liters <= 0) return 0;
  const extract = liters * 1000 * gravity * (platoFromSg(gravity) / 100);
  const rate = cells / extract;
  const perGram = rate < 1.4 ? 1.4 : rate < 3.5 ? 2.33 - 0.67 * rate : 0;
  return extract * perGram * (stirPlate ? 1 : 0.5);
}
/** Grams of dry malt extract for a starter of `liters` at `gravity` (DME ≈ 384 points·L/kg). */
export function starterDme(liters: number, gravity: number): number {
  return ((gravity - 1) * 1000 * liters * 1000) / 384;
}
export type PitchPlan = { needed: number; packCells: number; viability: number; grown: number; total: number; suggestLiters: number | null };
export function pitchPlan(starter: YeastStarter, batchLiters: number, og: number, today = new Date()): PitchPlan {
  const needed = cellsNeeded(batchLiters, og, Number(starter.pitch_rate) || 0.75);
  const via = viability(starter.yeast_form, starter.package_date, today);
  const packCells = (Number(starter.packs) || 0) * (Number(starter.cells_per_pack_billion) || 0) * via;
  const gravity = Number(starter.starter_gravity) || 1.036;
  const grow = (liters: number) => (starter.yeast_form === "liquid" ? starterGrowth(packCells, liters, gravity, starter.stir_plate) : 0);
  const grown = starter.use_starter ? grow(Number(starter.starter_liters) || 0) : 0;
  let suggestLiters: number | null = null;
  if (starter.yeast_form === "liquid" && packCells + grown < needed) {
    for (let liters = 0.5; liters <= 6; liters += 0.25) {
      if (packCells + grow(liters) >= needed) { suggestLiters = liters; break; }
    }
  }
  return { needed, packCells, viability: via, grown, total: packCells + grown, suggestLiters };
}
export const DEFAULT_STARTER: YeastStarter = {
  yeast_form: "liquid", packs: "1", cells_per_pack_billion: "100", package_date: null, pitch_rate: "0.75",
  use_starter: false, starter_liters: "1.5", starter_gravity: "1.036", stir_plate: true,
};
export const PITCH_RATES = [
  { value: "0.35", label: "0.35 · Pro ale, low (Mr Malty 'mfr')" },
  { value: "0.5", label: "0.5 · Ale, low gravity" },
  { value: "0.75", label: "0.75 · Ale (standard)" },
  { value: "1", label: "1.0 · Ale, high gravity" },
  { value: "1.5", label: "1.5 · Lager" },
  { value: "2", label: "2.0 · Lager, high gravity" },
];

// ---------- water ----------
/** ppm added by 1 g of each salt in 1 L of water. */
export const SALTS: { key: string; label: string; adds: Partial<Record<Ion, number>> }[] = [
  { key: "gypsum", label: "Gypsum (CaSO₄)", adds: { calcium: 232.8, sulfate: 557.9 } },
  { key: "cacl2", label: "Calcium chloride (CaCl₂)", adds: { calcium: 272.6, chloride: 482.3 } },
  { key: "epsom", label: "Epsom salt (MgSO₄)", adds: { magnesium: 98.6, sulfate: 389.7 } },
  { key: "nacl", label: "Table salt (NaCl)", adds: { sodium: 393.4, chloride: 606.6 } },
];
const n = (value: unknown) => (value === null || value === undefined || value === "" ? null : Number(value));
/** Salt additions (grams for `liters`) that bring `source` closest to `target`
 * (non-negative least squares by coordinate descent over the ions the target sets). */
export function saltAdditions(source: Ions, target: Ions, liters: number) {
  const ions = IONS.map((i) => i.key).filter((ion) => n(target[ion]) !== null && ion !== "bicarbonate");
  const x = SALTS.map(() => 0);
  const residual = (ion: Ion) =>
    (n(source[ion]) ?? 0) + SALTS.reduce((sum, salt, j) => sum + (salt.adds[ion] ?? 0) * x[j], 0) - (n(target[ion]) ?? 0);
  for (let round = 0; round < 300; round++) {
    SALTS.forEach((salt, j) => {
      const norm = ions.reduce((sum, ion) => sum + (salt.adds[ion] ?? 0) ** 2, 0);
      if (!norm) return;
      const gradient = ions.reduce((sum, ion) => sum + (salt.adds[ion] ?? 0) * residual(ion), 0);
      x[j] = Math.max(0, x[j] - gradient / norm);
    });
  }
  const result: Record<Ion, number> = Object.fromEntries(
    IONS.map(({ key }) => [key, (n(source[key]) ?? 0) + SALTS.reduce((sum, salt, j) => sum + (salt.adds[key] ?? 0) * x[j], 0)]),
  ) as Record<Ion, number>;
  return {
    salts: SALTS.map((salt, j) => ({ key: salt.key, label: salt.label, grams: x[j] * liters })).filter((s) => s.grams >= 0.05),
    result,
  };
}
export function sulfateChloride(ions: Ions): number | null {
  const so4 = n(ions.sulfate);
  const cl = n(ions.chloride);
  return so4 === null || !cl ? null : so4 / cl;
}
/** Target profiles to start from (common brewing-water targets and classic city waters). */
export const WATER_PROFILES: { name: string; note: string; target: Record<Ion, number> }[] = [
  { name: "Balanced", note: "SO₄:Cl about 1:1, most styles", target: { calcium: 80, magnesium: 5, sodium: 25, sulfate: 80, chloride: 80, bicarbonate: 0 } },
  { name: "Hoppy / West Coast", note: "Sulfate forward, crisp bitterness", target: { calcium: 110, magnesium: 10, sodium: 15, sulfate: 250, chloride: 50, bicarbonate: 0 } },
  { name: "Hazy / NEIPA", note: "Chloride forward, soft and round", target: { calcium: 110, magnesium: 10, sodium: 15, sulfate: 100, chloride: 175, bicarbonate: 0 } },
  { name: "Malty", note: "Chloride forward for malt-led ales", target: { calcium: 60, magnesium: 5, sodium: 20, sulfate: 50, chloride: 100, bicarbonate: 0 } },
  { name: "Soft lager", note: "Pilsner and helles", target: { calcium: 30, magnesium: 3, sodium: 5, sulfate: 30, chloride: 30, bicarbonate: 0 } },
  { name: "Burton on Trent", note: "Classic English IPA water", target: { calcium: 295, magnesium: 45, sodium: 55, sulfate: 725, chloride: 25, bicarbonate: 300 } },
  { name: "Dublin", note: "Classic stout water", target: { calcium: 118, magnesium: 4, sodium: 12, sulfate: 55, chloride: 19, bicarbonate: 319 } },
  { name: "Pilsen", note: "Very soft", target: { calcium: 7, magnesium: 2, sodium: 2, sulfate: 5, chloride: 5, bicarbonate: 15 } },
  { name: "Munich", note: "Carbonate water for dark lagers", target: { calcium: 76, magnesium: 17, sodium: 2, sulfate: 41, chloride: 2, bicarbonate: 152 } },
];

// ---------- fermentation ----------
type Preset = { name: string; steps: { name: string; days: number; tempF: number; endF?: number }[] };
export const FERMENTATION_PRESETS: Preset[] = [
  { name: "Ale, single stage", steps: [{ name: "Primary", days: 14, tempF: 67 }] },
  { name: "Ale, two stage", steps: [{ name: "Primary", days: 7, tempF: 67 }, { name: "Secondary", days: 7, tempF: 67 }, { name: "Conditioning", days: 14, tempF: 38 }] },
  { name: "Hazy IPA, dry hop and cold crash", steps: [{ name: "Primary", days: 4, tempF: 66, endF: 68 }, { name: "Dry hop / free rise", days: 5, tempF: 68, endF: 70 }, { name: "Cold crash", days: 2, tempF: 36 }, { name: "Conditioning", days: 7, tempF: 38 }] },
  { name: "Lager", steps: [{ name: "Primary", days: 14, tempF: 50 }, { name: "Diacetyl rest", days: 3, tempF: 62 }, { name: "Lagering", days: 30, tempF: 34 }] },
  { name: "Kveik", steps: [{ name: "Primary", days: 5, tempF: 85 }, { name: "Conditioning", days: 7, tempF: 38 }] },
];
export function presetFermentation(preset: Preset): Fermentation {
  return {
    profile: preset.name,
    steps: preset.steps.map((s) => ({
      name: s.name,
      days: String(s.days),
      temperature_c: fToC(s.tempF).toFixed(1),
      end_temperature_c: s.endF === undefined ? null : fToC(s.endF).toFixed(1),
    })),
  };
}
export function totalDays(fermentation: Fermentation | null): number {
  return (fermentation?.steps ?? []).reduce((sum, s) => sum + (Number(s.days) || 0), 0);
}

// ---------- mash ----------
type MashPreset = { name: string; steps: { name: string; tempF: number; minutes: number }[] };
export const MASH_PRESETS: MashPreset[] = [
  { name: "Single infusion, medium body (152°F)", steps: [{ name: "Saccharification", tempF: 152, minutes: 60 }] },
  { name: "Single infusion, light body (148°F)", steps: [{ name: "Saccharification", tempF: 148, minutes: 75 }] },
  { name: "Single infusion, full body (156°F)", steps: [{ name: "Saccharification", tempF: 156, minutes: 45 }] },
  { name: "Single infusion with mash out", steps: [{ name: "Saccharification", tempF: 152, minutes: 60 }, { name: "Mash out", tempF: 168, minutes: 10 }] },
  { name: "Step mash (protein, sacch, mash out)", steps: [{ name: "Protein rest", tempF: 122, minutes: 15 }, { name: "Saccharification", tempF: 152, minutes: 60 }, { name: "Mash out", tempF: 168, minutes: 10 }] },
  { name: "Hochkurz (lager)", steps: [{ name: "Beta rest", tempF: 145, minutes: 30 }, { name: "Alpha rest", tempF: 160, minutes: 30 }, { name: "Mash out", tempF: 168, minutes: 10 }] },
];
export function presetMash(preset: MashPreset): MashStep[] {
  return preset.steps.map((s) => ({ name: s.name, temperature_c: fToC(s.tempF).toFixed(2), minutes: s.minutes }));
}

export const DEFAULT_CARBONATION: Carbonation = { method: "keg", volumes: "2.4", temperature_c: fToC(38).toFixed(1), primer: null };
export const CARBONATION_METHODS: { key: CarbonationMethod; label: string }[] = [
  { key: "keg", label: "Keg, force carbonate" },
  { key: "bottle", label: "Bottle, priming sugar" },
  { key: "keg_primed", label: "Keg, priming sugar" },
];
