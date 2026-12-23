/** Per-device app settings (like Brewfather's General > Theme and Units presets). */
export type Theme = "auto" | "light" | "dark";
export type UnitSystem = "us" | "metric";

export type Palette = "slate" | "hops" | "copper" | "amber";

/** Color schemes in Settings > Color; the first is the default. Swatches = [background, main, accent]. */
export const PALETTES: { key: Palette; label: string; note: string; swatch: [string, string, string] }[] = [
  { key: "slate", label: "Slate", note: "Navy and steel blue", swatch: ["#f4f6f9", "#1e3a5f", "#7cc4ff"] },
  { key: "hops", label: "Hops", note: "Deep green and fresh hop", swatch: ["#f4f6f1", "#2f5d34", "#b8e07a"] },
  { key: "copper", label: "Copper", note: "Brew-kettle copper and red", swatch: ["#f7f3f1", "#7a2e1d", "#f2b48a"] },
  { key: "amber", label: "Amber", note: "Charcoal and amber (the old look)", swatch: ["#f6f4f0", "#292524", "#f59e0b"] },
];

const THEME_KEY = "brewing.theme";
const PALETTE_KEY = "brewing.palette";
const TEXT_KEY = "brewing.textSize";
export const TASTER_KEY = "brewing.lastTaster";

export type TextSize = "normal" | "large";
const UNITS_KEY = "brewing.units";

const TEMP_KEY = "brewing.tempUnit";

type Reader = Pick<Storage, "getItem"> | undefined;
type Writer = Pick<Storage, "setItem"> | undefined;

export function loadTheme(storage: Reader): Theme {
  const value = storage?.getItem(THEME_KEY);
  return value === "light" || value === "dark" ? value : "auto";
}

export function saveTheme(storage: Writer, theme: Theme) {
  storage?.setItem(THEME_KEY, theme);
}

/** "auto" leaves the attribute off so the CSS follows the device's dark-mode setting. */
export function applyTheme(root: HTMLElement, theme: Theme) {
  if (theme === "auto") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
}

export function loadPalette(storage: Reader): Palette {
  const value = storage?.getItem(PALETTE_KEY);
  return PALETTES.some((item) => item.key === value) ? (value as Palette) : "slate";
}

export function savePalette(storage: Writer, palette: Palette) {
  storage?.setItem(PALETTE_KEY, palette);
}

/** Slate is the default, so it leaves the attribute off. */
export function applyPalette(root: HTMLElement, palette: Palette) {
  if (palette === "slate") root.removeAttribute("data-palette");
  else root.setAttribute("data-palette", palette);
}

export function loadTextSize(storage: Reader): TextSize {
  return storage?.getItem(TEXT_KEY) === "large" ? "large" : "normal";
}

export function saveTextSize(storage: Writer, size: TextSize) {
  storage?.setItem(TEXT_KEY, size);
}

/** Large text scales the whole app (sizes are in rem), handy on a phone at brew day. */
export function applyTextSize(root: HTMLElement, size: TextSize) {
  if (size === "large") root.setAttribute("data-text", "large");
  else root.removeAttribute("data-text");
}

export function loadUnits(storage: Reader): UnitSystem {
  return storage?.getItem(UNITS_KEY) === "metric" ? "metric" : "us";
}

export function saveUnits(storage: Writer, units: UnitSystem) {
  storage?.setItem(UNITS_KEY, units);
}

/** °F or °C on the brew-day screen, separate from weights and volumes: thermometers and
 * density meters often read °C in a US brewery. Follows the units until it is picked.
 * "us" is °F and "metric" is °C, so it goes straight into formatTemp. */
export function loadTempUnit(storage: Reader): UnitSystem {
  const value = storage?.getItem(TEMP_KEY);
  return value === "us" || value === "metric" ? value : loadUnits(storage);
}

export function saveTempUnit(storage: Writer, unit: UnitSystem) {
  storage?.setItem(TEMP_KEY, unit);
}

/** Runs before the page paints (in <head>) so a dark theme or chosen palette never flashes. */
export const THEME_BOOT_SCRIPT = `try{var d=document.documentElement,t=localStorage.getItem("${THEME_KEY}"),p=localStorage.getItem("${PALETTE_KEY}");if(t==="light"||t==="dark")d.setAttribute("data-theme",t);if(p==="hops"||p==="copper"||p==="amber")d.setAttribute("data-palette",p);if(localStorage.getItem("${TEXT_KEY}")==="large")d.setAttribute("data-text","large")}catch(e){}`;

/** Reads browser storage only on the client, so the server render never touches it. */
export function clientStorage(): Storage | undefined {
  return typeof window === "undefined" ? undefined : window.localStorage;
}
