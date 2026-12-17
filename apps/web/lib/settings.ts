/** Per-device app settings (like Brewfather's General > Theme and Units presets). */
export type Theme = "auto" | "light" | "dark";
export type UnitSystem = "us" | "metric";

const THEME_KEY = "brewing.theme";
const UNITS_KEY = "brewing.units";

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

export function loadUnits(storage: Reader): UnitSystem {
  return storage?.getItem(UNITS_KEY) === "metric" ? "metric" : "us";
}

export function saveUnits(storage: Writer, units: UnitSystem) {
  storage?.setItem(UNITS_KEY, units);
}

/** Runs before the page paints (in <head>) so a dark theme never flashes light. */
export const THEME_BOOT_SCRIPT = `try{var t=localStorage.getItem("${THEME_KEY}");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}`;

/** Reads browser storage only on the client, so the server render never touches it. */
export function clientStorage(): Storage | undefined {
  return typeof window === "undefined" ? undefined : window.localStorage;
}
