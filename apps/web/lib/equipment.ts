/** Equipment profiles: fields shown on the Equipment page (stored in L and fractions,
 * shown in gal and % for US units) and starting templates like BeerSmith's stock list. */
import type { UnitSystem } from "@/lib/settings";

export type EquipmentProfile = {
  id: string;
  name: string;
  is_default: boolean;
  recipe_count: number;
  default_batch_liters: string;
  brewhouse_efficiency: string;
  mash_efficiency: string | null;
  boil_off_liters_per_hour: string;
  kettle_loss_liters: string;
  mash_tun_deadspace_liters: string;
  fermenter_loss_liters: string;
  packaging_loss_liters: string;
  grain_absorption_liters_per_kg: string;
  hop_absorption_liters_per_kg: string;
  whirlpool_minutes: number;
};

type Kind = "volume" | "percent" | "absorption" | "minutes";
export type EquipmentField = { key: keyof EquipmentProfile; label: string; kind: Kind; required?: boolean; summary?: boolean; unit: (u: UnitSystem) => string };

const LITERS_PER_GAL = 3.785411784;
// L/kg -> qt/lb: 1 L/kg = 1.0567 qt / 2.2046 lb
const QT_LB_PER_L_KG = 1.05668821 / 2.20462262;
const volumeUnit = (u: UnitSystem) => (u === "metric" ? "L" : "gal");

export const EQUIPMENT_FIELDS: EquipmentField[] = [
  { key: "default_batch_liters", label: "Batch size", kind: "volume", required: true, summary: true, unit: volumeUnit },
  { key: "brewhouse_efficiency", label: "Brewhouse efficiency", kind: "percent", required: true, summary: true, unit: () => "%" },
  { key: "boil_off_liters_per_hour", label: "Boil-off rate", kind: "volume", required: true, summary: true, unit: (u) => `${volumeUnit(u)}/hr` },
  { key: "kettle_loss_liters", label: "Kettle trub loss", kind: "volume", summary: true, unit: volumeUnit },
  { key: "mash_tun_deadspace_liters", label: "Mash tun deadspace", kind: "volume", summary: true, unit: volumeUnit },
  { key: "fermenter_loss_liters", label: "Fermenter loss", kind: "volume", summary: true, unit: volumeUnit },
  { key: "packaging_loss_liters", label: "Packaging loss", kind: "volume", unit: volumeUnit },
  { key: "grain_absorption_liters_per_kg", label: "Grain absorption", kind: "absorption", unit: (u) => (u === "metric" ? "L/kg" : "qt/lb") },
  { key: "whirlpool_minutes", label: "Whirlpool / hop stand", kind: "minutes", summary: true, unit: () => "min" },
];

const round = (value: number, places = 2) => String(Math.round(value * 10 ** places) / 10 ** places);

export function toDisplay(field: EquipmentField, value: unknown, units: UnitSystem): string {
  if (value === null || value === undefined || value === "") return "";
  const number = Number(value);
  if (!Number.isFinite(number)) return "";
  if (field.kind === "percent") return round(number * 100, 1);
  if (field.kind === "volume") return units === "metric" ? round(number) : round(number / LITERS_PER_GAL);
  if (field.kind === "absorption") return units === "metric" ? round(number, 3) : round(number * QT_LB_PER_L_KG, 3);
  return String(number);
}

export function fromDisplay(field: EquipmentField, text: string, units: UnitSystem): string | number {
  const number = Number(text);
  if (field.kind === "percent") return round(number / 100, 4);
  if (field.kind === "volume") return units === "metric" ? round(number, 3) : round(number * LITERS_PER_GAL, 3);
  if (field.kind === "absorption") return units === "metric" ? round(number, 4) : round(number / QT_LB_PER_L_KG, 4);
  return Math.round(number);
}

const gal = (value: number) => round(value * LITERS_PER_GAL, 3);
type Template = Partial<EquipmentProfile> & { name: string };
/** Starting points modelled on BeerSmith's stock profiles; adjust to your own system. */
export const EQUIPMENT_TEMPLATES: Template[] = [
  { name: "All grain, 10 gal, cooler mash tun", default_batch_liters: gal(10), brewhouse_efficiency: "0.72", boil_off_liters_per_hour: gal(1.13), kettle_loss_liters: gal(1), mash_tun_deadspace_liters: gal(0.8), fermenter_loss_liters: gal(0.75), packaging_loss_liters: "0", grain_absorption_liters_per_kg: "0.96", whirlpool_minutes: 0 },
  { name: "All grain, 5 gal, cooler mash tun", default_batch_liters: gal(5), brewhouse_efficiency: "0.72", boil_off_liters_per_hour: gal(0.54), kettle_loss_liters: gal(0.75), mash_tun_deadspace_liters: gal(0.25), fermenter_loss_liters: gal(0.4), packaging_loss_liters: "0", grain_absorption_liters_per_kg: "0.96", whirlpool_minutes: 0 },
  { name: "3-vessel electric, 10 gal", default_batch_liters: gal(10.5), brewhouse_efficiency: "0.72", boil_off_liters_per_hour: gal(0.75), kettle_loss_liters: gal(0.5), mash_tun_deadspace_liters: gal(0.38), fermenter_loss_liters: gal(0.5), packaging_loss_liters: "0", grain_absorption_liters_per_kg: "0.96", whirlpool_minutes: 20 },
  { name: "BIAB, 10 gal", default_batch_liters: gal(10), brewhouse_efficiency: "0.70", boil_off_liters_per_hour: gal(1.8), kettle_loss_liters: gal(1.5), mash_tun_deadspace_liters: "0", fermenter_loss_liters: gal(0.74), packaging_loss_liters: "0", grain_absorption_liters_per_kg: "0.6", whirlpool_minutes: 0 },
  { name: "BIAB, 5 gal", default_batch_liters: gal(5), brewhouse_efficiency: "0.70", boil_off_liters_per_hour: gal(1.42), kettle_loss_liters: gal(0.75), mash_tun_deadspace_liters: "0", fermenter_loss_liters: gal(0.4), packaging_loss_liters: "0", grain_absorption_liters_per_kg: "0.6", whirlpool_minutes: 0 },
  { name: "7 BBL brewhouse (pro)", default_batch_liters: gal(217), brewhouse_efficiency: "0.80", boil_off_liters_per_hour: gal(14), kettle_loss_liters: gal(8), mash_tun_deadspace_liters: gal(2), fermenter_loss_liters: gal(10), packaging_loss_liters: gal(3), grain_absorption_liters_per_kg: "0.96", whirlpool_minutes: 20 },
  { name: "Blank", default_batch_liters: "", brewhouse_efficiency: "", boil_off_liters_per_hour: "" },
];
