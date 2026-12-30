"use client";

import Link from "next/link";
import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch, setPageBrewery } from "@/lib/api";
import { loadGravityUnit, saveGravityUnit, type GravityUnit } from "@/lib/gravity";
import {
  PALETTES,
  TASTER_KEY,
  applyPalette,
  applyTextSize,
  applyTheme,
  clientStorage,
  loadPalette,
  loadTextSize,
  loadTempUnit,
  loadTheme,
  loadUnits,
  savePalette,
  saveTempUnit,
  saveTextSize,
  saveTheme,
  saveUnits,
  type Palette,
  type TextSize,
  type Theme,
  type UnitSystem,
} from "@/lib/settings";
import { DEFAULT_NAME, MAX_NAME, breweriesChanged, logoPng, logoUrl, rememberBrewery, type Me } from "@/lib/brewery";
import { InfoTip } from "@/app/components/info-tip";

import { BreweriesAndPeople } from "./access";
import { ProfileFields } from "./profile";

/** Sections follow Brewfather's Settings: General (theme), Units, then account. Saved on this device. */
export default function Settings() {
  const router = useRouter();
  // Read on the client; the page shows only after /auth/me answers, so the server render never differs.
  const [theme, setTheme] = useState<Theme>(() => loadTheme(clientStorage()));
  const [palette, setPalette] = useState<Palette>(() => loadPalette(clientStorage()));
  const [textSize, setTextSize] = useState<TextSize>(() => loadTextSize(clientStorage()));
  const [taster, setTaster] = useState(() => clientStorage()?.getItem(TASTER_KEY) ?? "");
  const [units, setUnits] = useState<UnitSystem>(() => loadUnits(clientStorage()));
  const [temps, setTemps] = useState<UnitSystem>(() => loadTempUnit(clientStorage()));
  const [gravity, setGravity] = useState<GravityUnit>(() => loadGravityUnit(clientStorage()));
  const [me, setMe] = useState<Me>();
  const [brewery, setBrewery] = useState("");
  const [logo, setLogo] = useState<string | null>(null);
  const [breweryError, setBreweryError] = useState("");
  const [saved, setSaved] = useState("");

  useEffect(() => {
    apiFetch<Me>("/auth/me")
      .then((me) => { setMe(me); setBrewery(me.brewery_name ?? ""); setLogo(me.brewery_logo_version); })
      .catch((reason) => { if (reason instanceof ApiError && reason.status === 401) router.replace("/login"); });
  }, [router]);

  function flash(text: string) {
    setSaved(text);
    window.setTimeout(() => setSaved(""), 1500);
  }

  function chooseTheme(next: Theme) {
    setTheme(next);
    saveTheme(window.localStorage, next);
    applyTheme(document.documentElement, next);
    flash("Theme saved");
  }

  function choosePalette(next: Palette) {
    setPalette(next);
    savePalette(window.localStorage, next);
    applyPalette(document.documentElement, next);
    flash("Colors saved");
  }

  function chooseTextSize(next: TextSize) {
    setTextSize(next);
    saveTextSize(window.localStorage, next);
    applyTextSize(document.documentElement, next);
    flash("Text size saved");
  }

  async function saveBrewery(event: FormEvent) {
    event.preventDefault();
    await changeBrewery("Brewery name saved", async () => {
      const me = await apiFetch<Me>("/auth/me", { method: "PATCH", body: JSON.stringify({ brewery_name: brewery }) });
      setBrewery(me.brewery_name ?? "");
      return me;
    });
  }

  async function changeBrewery(done: string, send: () => Promise<Me>) {
    setBreweryError("");
    try {
      const next = await send();
      setMe(next);
      setLogo(next.brewery_logo_version);
      rememberBrewery(next);
      breweriesChanged(); // The header's menu shows the name too.
      flash(done);
    } catch (cause) {
      setBreweryError(cause instanceof Error ? cause.message : "Could not save");
    }
  }

  function pickLogo(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // so the same file can be picked again
    if (!file) return;
    void changeBrewery("Logo saved", async () =>
      apiFetch<Me>("/auth/me/logo", { method: "PUT", body: await logoPng(file), headers: { "Content-Type": "image/png" } }));
  }

  async function signOut() {
    await apiFetch("/auth/logout", { method: "POST" }).catch(() => undefined);
    sessionStorage.removeItem("csrf_token");
    setPageBrewery(null);
    router.replace("/login");
  }

  const choice = <T extends string>(name: string, value: T, current: T, label: string, onPick: (value: T) => void) => (
    <label className={`choice ${current === value ? "on" : ""}`}>
      <input type="radio" name={name} value={value} checked={current === value} onChange={() => onPick(value)} />
      {label}
    </label>
  );

  if (!me) return <div className="page-shell compact-page"><p className="muted">Loading settings…</p></div>;

  return (
    <div className="page-shell compact-page settings-page">
      <div className="list-head"><h1>Settings</h1>{saved && <span className="muted small" aria-live="polite">{saved}</span>}</div>

      <section className="card compact-card settings-group" aria-labelledby="general-heading">
        <h2 id="general-heading" className="compact-title">General</h2>
        {me.is_admin && (
          <>
            <form className="setting-row" onSubmit={saveBrewery}>
              <label htmlFor="brewery-name">Brewery name</label>
              <span className="brewery-name-field">
                <input id="brewery-name" className="short-input" value={brewery} maxLength={MAX_NAME} placeholder={DEFAULT_NAME} onChange={(event) => setBrewery(event.target.value)} />
                <button type="submit" className="tool-button">Save</button>
              </span>
            </form>
            <div className="setting-row">
              <span>Brewery logo</span>
              <span className="brewery-name-field">
                {/* eslint-disable-next-line @next/next/no-img-element -- already small, and behind sign-in */}
                {logo && <img className="brand-logo" src={logoUrl(logo)} alt="Your brewery logo" />}
                <label className="tool-button file-button">{logo ? "Change logo" : "Choose logo"}
                  <input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" onChange={pickLogo} />
                </label>
                {logo && <button type="button" className="tool-button" onClick={() => changeBrewery("Logo removed", () => apiFetch<Me>("/auth/me/logo", { method: "DELETE" }))}>Remove logo</button>}
              </span>
            </div>
            {breweryError && <div className="alert error" role="alert">{breweryError}</div>}
            <p className="small muted">The name and logo replace &ldquo;{DEFAULT_NAME}&rdquo; at the top of the app, on every device{me.breweries.length > 1 ? ", for the brewery that is open now" : ""}.</p>
          </>
        )}
        <div className="setting-row">
          <span>Theme</span>
          <div className="choices" role="radiogroup" aria-label="Theme">
            {choice("theme", "auto", theme, "Auto", chooseTheme)}
            {choice("theme", "light", theme, "Light", chooseTheme)}
            {choice("theme", "dark", theme, "Dark", chooseTheme)}
          </div>
        </div>
        <p className="small muted">Auto follows your phone or computer&apos;s dark mode.</p>
        <div className="setting-row palette-row">
          <span>Colors</span>
          <div className="palettes" role="radiogroup" aria-label="Colors">
            {PALETTES.map((item) => (
              <label key={item.key} className={`palette-choice ${palette === item.key ? "on" : ""}`}>
                <input type="radio" name="palette" value={item.key} checked={palette === item.key} onChange={() => choosePalette(item.key)} />
                <span className="swatch" aria-hidden="true">{item.swatch.map((color) => <i key={color} style={{ background: color }} />)}</span>
                <span><strong>{item.label}</strong><small>{item.note}</small></span>
              </label>
            ))}
          </div>
        </div>
        <div className="setting-row">
          <span>Text size</span>
          <div className="choices" role="radiogroup" aria-label="Text size">
            {choice("text", "normal", textSize, "Normal", chooseTextSize)}
            {choice("text", "large", textSize, "Large", chooseTextSize)}
          </div>
        </div>
      </section>

      <section className="card compact-card settings-group" aria-labelledby="units-heading">
        <h2 id="units-heading" className="compact-title">Units <InfoTip topic="units" label="units" /></h2>
        <div className="setting-row">
          <span>Weights and volumes</span>
          <div className="choices" role="radiogroup" aria-label="Weights and volumes">
            {choice("units", "us", units, "US (lb, oz, gal)", (value) => { setUnits(value); saveUnits(window.localStorage, value); flash("Units saved"); })}
            {choice("units", "metric", units, "Metric (kg, g, L)", (value) => { setUnits(value); saveUnits(window.localStorage, value); flash("Units saved"); })}
          </div>
        </div>
        <div className="setting-row">
          <span>Gravity</span>
          <div className="choices" role="radiogroup" aria-label="Gravity">
            {choice("gravity", "sg", gravity, "SG (1.050)", (value) => { setGravity(value); saveGravityUnit(window.localStorage, value); flash("Gravity saved"); })}
            {choice("gravity", "plato", gravity, "°Plato", (value) => { setGravity(value); saveGravityUnit(window.localStorage, value); flash("Gravity saved"); })}
          </div>
        </div>
        <div className="setting-row">
          <span>Brew-day temperature</span>
          <div className="choices" role="radiogroup" aria-label="Brew-day temperature">
            {choice("temps", "us", temps, "°F", (value) => { setTemps(value); saveTempUnit(window.localStorage, value); flash("Temperature saved"); })}
            {choice("temps", "metric", temps, "°C", (value) => { setTemps(value); saveTempUnit(window.localStorage, value); flash("Temperature saved"); })}
          </div>
        </div>
        <p className="small muted">Recipe pages show °C with Metric and °F with US. The brew-day screen has its own °F/°C and SG/°P switches at the top.</p>
      </section>

      <section className="card compact-card settings-group" aria-labelledby="brewing-heading">
        <h2 id="brewing-heading" className="compact-title">Brewing <InfoTip topic="brewingSettings" label="brewing defaults" /></h2>
        <div className="setting-row"><span>Equipment profiles (default for new recipes)</span><Link className="tool-button" href="/equipment">Equipment</Link></div>
        <div className="setting-row"><span>Refractometer, hydrometer, ABV and dilution</span><Link className="tool-button" href="/tools">Tools</Link></div>
      </section>

      <section className="card compact-card settings-group" aria-labelledby="profile-heading">
        <h2 id="profile-heading" className="compact-title">Profile</h2>
        <ProfileFields me={me} onChange={setMe} onSaved={flash} />
        <div className="setting-row">
          <label htmlFor="taster-name">Taster name on new tastings</label>
          <input id="taster-name" className="short-input" value={taster} maxLength={120} placeholder={me.display_name || me.username}
            onChange={(event) => setTaster(event.target.value)}
            onBlur={() => { window.localStorage.setItem(TASTER_KEY, taster.trim()); flash("Taster name saved"); }} />
        </div>
        <div className="setting-row"><span>Session</span><button type="button" className="tool-button danger" onClick={signOut}>Sign out</button></div>
      </section>

      <section className="card compact-card settings-group" aria-labelledby="comments-heading">
        <h2 id="comments-heading" className="compact-title">Comments</h2>
        <div className="setting-row"><span>What reviewers and others wrote about the app, recipes and batches</span><Link className="tool-button" href="/comments">All comments</Link></div>
      </section>

      {me.is_admin && <BreweriesAndPeople me={me} onSaved={flash} />}

      <section className="card compact-card settings-group" aria-labelledby="app-heading">
        <h2 id="app-heading" className="compact-title">Application</h2>
        <div className="setting-row"><span>Settings are saved</span><span className="muted">on this device, except brewery and profile details</span></div>
        <div className="setting-row"><span>After a NAS update</span><button type="button" className="tool-button" onClick={() => window.location.reload()}>Reload app</button></div>
      </section>
    </div>
  );
}
