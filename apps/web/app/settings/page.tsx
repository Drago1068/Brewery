"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { loadGravityUnit, saveGravityUnit, type GravityUnit } from "@/lib/gravity";
import { applyTheme, clientStorage, loadTheme, loadUnits, saveTheme, saveUnits, type Theme, type UnitSystem } from "@/lib/settings";

/** Sections follow Brewfather's Settings: General (theme), Units, then account. Saved on this device. */
export default function Settings() {
  const router = useRouter();
  // Read on the client; the page shows only after /auth/me answers, so the server render never differs.
  const [theme, setTheme] = useState<Theme>(() => loadTheme(clientStorage()));
  const [units, setUnits] = useState<UnitSystem>(() => loadUnits(clientStorage()));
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
      </section>

      <section className="card compact-card settings-group" aria-labelledby="units-heading">
        <h2 id="units-heading" className="compact-title">Units</h2>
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
        <p className="small muted">Used on the recipe list, recipe pages, recipe editing and Active Brews. Temperatures are still °F.</p>
      </section>

      <section className="card compact-card settings-group" aria-labelledby="profile-heading">
        <h2 id="profile-heading" className="compact-title">Profile</h2>
        <div className="setting-row"><span>Signed in as</span><strong>{user}</strong></div>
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
