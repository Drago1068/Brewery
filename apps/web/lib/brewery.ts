import { apiFetch, setPageBrewery } from "./api";

/** The brewery's name and logo, shown in place of the app's own. The server holds them so every
 * device shares them; this device keeps a copy so the header doesn't flash the default. */
export const DEFAULT_NAME = "Brewing Platform";
export const MAX_NAME = 60;
export const MIN_PASSWORD = 12;
const NAME_KEY = "brewing.breweryName";
const LOGO_KEY = "brewing.breweryLogo";
const CHANGED = "brewing:brewery";

export type Brewery = { brewery_name: string | null; brewery_logo_version: string | null };
export type BreweryRef = { id: string; name: string | null };
/** Who is signed in, the brewery that is open, and every brewery they can open. */
export type Me = Brewery & {
  id: string;
  username: string;
  display_name: string | null;
  is_admin: boolean;
  /** Looks and comments; the server refuses every other save. */
  is_reviewer: boolean;
  /** May confirm that someone else has shown an Academy skill. */
  can_sign_off: boolean;
  brewery_id: string;
  breweries: BreweryRef[];
};

export const breweryLabel = (brewery: BreweryRef) => brewery.name || "Unnamed brewery";

export const cachedName = () => window.localStorage.getItem(NAME_KEY) || DEFAULT_NAME;
/** Version of the logo, or "" when there is none. */
export const cachedLogo = () => window.localStorage.getItem(LOGO_KEY) || "";
export const logoUrl = (version: string) => `/api/v1/auth/me/logo?v=${version}`;

export function rememberBrewery(brewery: Brewery) {
  const next: [string, string][] = [[NAME_KEY, brewery.brewery_name ?? ""], [LOGO_KEY, brewery.brewery_logo_version ?? ""]];
  const changed = next.filter(([key, value]) => (window.localStorage.getItem(key) ?? "") !== value);
  if (!changed.length) return;
  for (const [key, value] of changed) window.localStorage.setItem(key, value);
  window.dispatchEvent(new Event(CHANGED));
}

/** Opens another brewery and starts from the recipe list, so nothing of the last one stays on screen. */
export async function openBrewery(id: string) {
  const me = await apiFetch<Me>("/auth/brewery", { method: "POST", body: JSON.stringify({ brewery_id: id }) });
  setPageBrewery(me.brewery_id);
  rememberBrewery(me);
  // A full load on purpose: every screen, and the brewery this page saves to, starts over.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/");
}

export function onBreweryChange(listener: () => void): () => void {
  window.addEventListener(CHANGED, listener);
  window.addEventListener("storage", listener);
  return () => {
    window.removeEventListener(CHANGED, listener);
    window.removeEventListener("storage", listener);
  };
}

const LIST_CHANGED = "brewing:breweries";
/** Settings added a brewery or changed who can open one: the header's menu asks again. */
export const breweriesChanged = () => window.dispatchEvent(new Event(LIST_CHANGED));
export function onBreweriesChange(listener: () => void): () => void {
  window.addEventListener(LIST_CHANGED, listener);
  return () => window.removeEventListener(LIST_CHANGED, listener);
}

/** Two letters for the badge: "Hop & Barrel Brewing" is HB, "Kettleworks" is KE. */
export function initials(name: string): string {
  const [first = "", second = ""] = name.match(/[\p{L}\p{N}]+/gu) ?? [];
  const letters = second ? [...first].slice(0, 1).concat([...second].slice(0, 1)) : [...first].slice(0, 2);
  return letters.join("").toUpperCase();
}

/** Longest side of the stored logo: sharp at header size on a high-density screen. */
const LOGO_PIXELS = 256;

/** Size that fits the limit without stretching or enlarging. SVGs can report no size at all. */
export function fitLogo(width: number, height: number): [number, number] {
  if (!width || !height) return [LOGO_PIXELS, LOGO_PIXELS];
  const scale = Math.min(1, LOGO_PIXELS / Math.max(width, height));
  return [Math.max(1, Math.round(width * scale)), Math.max(1, Math.round(height * scale))];
}

/** Any picture the browser can open, as a small PNG. */
export async function logoPng(file: File): Promise<Blob> {
  const source = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = source;
    await image.decode();
    const canvas = document.createElement("canvas");
    [canvas.width, canvas.height] = fitLogo(image.naturalWidth, image.naturalHeight);
    canvas.getContext("2d")?.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/png"));
    if (blob) return blob;
  } catch {
    // Not a picture this browser can read; the message below says so.
  } finally {
    URL.revokeObjectURL(source);
  }
  throw new Error("That file can't be read as a picture. Use a PNG, JPG, WebP or SVG.");
}
