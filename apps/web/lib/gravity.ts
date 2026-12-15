export type GravityUnit = "sg" | "plato";

const STORAGE_KEY = "brewing.gravityUnit";

/** Degrees Plato from specific gravity (same polynomial as the API's calculations). */
export function sgToPlato(sg: number): number {
  return -616.868 + 1111.14 * sg - 630.272 * sg ** 2 + 135.997 * sg ** 3;
}

/** Format a gravity for display in the chosen unit; blank or bad input reads "Not calculated". */
export function formatGravity(value: string | number | undefined | null, unit: GravityUnit): string {
  if (value === undefined || value === null || value === "") return "Not calculated";
  const sg = Number(value);
  if (!Number.isFinite(sg) || sg < 0.98) return "Not calculated";
  return unit === "plato" ? `${sgToPlato(sg).toFixed(1)} °P` : sg.toFixed(3);
}

export function loadGravityUnit(storage: Pick<Storage, "getItem"> | undefined): GravityUnit {
  return storage?.getItem(STORAGE_KEY) === "plato" ? "plato" : "sg";
}

export function saveGravityUnit(storage: Pick<Storage, "setItem"> | undefined, unit: GravityUnit) {
  storage?.setItem(STORAGE_KEY, unit);
}
