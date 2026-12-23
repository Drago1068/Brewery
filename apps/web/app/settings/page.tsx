"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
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
import { InfoTip } from "@/app/components/info-tip";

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
  const [user, setUser] = useState<string>();
  const [saved, setSaved] = useState("");

  useEffect(() => {
    apiFetch<{ username: string }>("/auth/me")
      .then((me) => setUser(me.username))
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

  async function signOut() {
    await apiFetch("/auth/logout", { method: "POST" }).catch(() => undefined);
    sessionStorage.removeItem("csrf_token");
    router.replace("/login");
  }

  const choice = <T extends string>(name: string, value: T, current: T, label: string, onPick: (value: T) => void) => (
    <label className={`choice ${current === value ? "on" : ""}`}>
      <input type="radio" name={name} value={value} checked={current === value} onChange={() => onPick(value)} />
      {label}
    </label>
  );

  if (!user) return <div className="page-shell compact-page"><p className="muted">Loading settings…</p></div>;

  return (
    <div className="page-shell compact-page settings-page">
      <div className="list-head"><h1>Settings</h1>{saved && <span className="muted small" aria-live="polite">{saved}</span>}</div>

      <section className="card compact-card settings-group" aria-labelledby="general-heading">
        <h2 id="general-heading" className="compact-title">General</h2>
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
        <div className="setting-row"><span>Signed in as</span><strong>{user}</strong></div>
        <div className="setting-row">
          <label htmlFor="taster-name">Taster name on new tastings</label>
          <input id="taster-name" className="short-input" value={taster} maxLength={120} placeholder={user}
            onChange={(event) => setTaster(event.target.value)}
            onBlur={() => { window.localStorage.setItem(TASTER_KEY, taster.trim()); flash("Taster name saved"); }} />
        </div>
        <div className="setting-row"><span>Session</span><button type="button" className="tool-button danger" onClick={signOut}>Sign out</button></div>
      </section>

      <section className="card compact-card settings-group" aria-labelledby="app-heading">
        <h2 id="app-heading" className="compact-title">Application</h2>
        <div className="setting-row"><span>Settings are saved</span><span className="muted">on this device</span></div>
        <div className="setting-row"><span>After a NAS update</span><button type="button" className="tool-button" onClick={() => window.location.reload()}>Reload app</button></div>
      </section>
    </div>
  );
}
