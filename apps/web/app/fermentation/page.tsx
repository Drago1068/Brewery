"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { fermenterName, finishText, formatDrop, STATUS, warningTexts, type FermentOverview, type FermentRow } from "@/lib/fermenting";
import { formatGravity, loadGravityUnit } from "@/lib/gravity";
import { formatTemp } from "@/lib/process";
import { clientStorage, loadTempUnit } from "@/lib/settings";
import { InfoTip } from "@/app/components/info-tip";

const TEMPERATURE: Record<string, string> = { too_warm: "Warmer than the recipe's schedule", too_cold: "Colder than the recipe's schedule" };

export default function FermentationPage() {
  const router = useRouter();
  const [data, setData] = useState<FermentOverview>();
  const [error, setError] = useState("");
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const [batch, setBatch] = useState("");
  const [fermenter, setFermenter] = useState("");
  const [now, setNow] = useState(() => Date.now());
  const [gravity] = useState(() => loadGravityUnit(clientStorage()));
  const [temps] = useState(() => loadTempUnit(clientStorage()));

  const load = useCallback(() => {
    apiFetch<FermentOverview>("/lab/fermentations")
      .then((next) => { setData(next); setNow(Date.now()); setError(""); })
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load your fermentations.");
      });
  }, [router]);
  useEffect(() => {
    load();
    const timer = window.setInterval(load, 5 * 60_000);
    return () => window.clearInterval(timer);
  }, [load]);

  async function run(action: () => Promise<{ id: string }>) {
    setBusy(true);
    setFormError("");
    try {
      const { id } = await action();
      router.push(`/fermentation/${id}`);
    } catch (cause) {
      setFormError((cause as Error).message);
      setBusy(false);
    }
  }
  function start(event: FormEvent) {
    event.preventDefault();
    void run(() => apiFetch(`/lab/batches/${batch}/fermentation/start`, { method: "POST", body: JSON.stringify({ fermenter: fermenter.trim() || null }) }));
  }

  if (!data) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading fermentations…</p>}</div>;
  const fermenting = data.batches.filter((row) => row.stage === "fermenting");
  const finished = data.batches.filter((row) => row.stage === "finished");

  const list = (rows: FermentRow[], label: string) => (
    <div className="recipe-table brew-table" role="table" aria-label={label}>
      {rows.map((row) => {
        const alerts = [...warningTexts(row).map((w) => w.title), ...row.warnings.flatMap((code) => TEMPERATURE[code] ?? [])];
        return (
          <Link className="ferment-row" role="row" key={row.id} href={`/fermentation/${row.id}`}>
            <span className="ferment-name">
              <strong>{fermenterName(row.fermenter)}</strong>
              <span>{row.label}</span>
              <small className="muted">{row.recipe_name} v{row.version_number}</small>
            </span>
            <span className="ferment-state"><strong className={`ferment-status ${STATUS[row.status].tone}`}>{STATUS[row.status].label}</strong>{row.days !== null && row.stage === "fermenting" && <small className="muted">Day {Math.floor(row.days) + 1}</small>}</span>
            <span className="ferment-number"><strong>{row.stage === "finished" ? formatGravity(row.fg, gravity) : row.gravity ? formatGravity(row.gravity, gravity) : "–"}</strong><small className="muted">{row.stage === "finished" ? "final" : row.drop_24h === null ? "gravity" : `down ${formatDrop(row, gravity)} in 24 h`}</small></span>
            <span className="ferment-number"><strong>{formatTemp(row.temperature_c, temps, 1)}</strong><small className="muted">{row.schedule ? `target ${formatTemp(row.schedule.temperature_c, temps)}` : "temperature"}</small></span>
            <span className="ferment-finish">{row.stage === "finished" ? "Rate and package it" : finishText(row, now)}</span>
            {alerts.length > 0 && <span className="ferment-alert">{alerts.join(". ")}</span>}
          </Link>
        );
      })}
    </div>
  );

  return (
    <div className="page-shell compact-page ferment-page">
      <div className="list-head">
        <h1>Fermentation <InfoTip topic="fermentationMenu" label="fermentation" /> <span className="muted">{fermenting.length}</span></h1>
      </div>
      {error && <div className="alert error" role="alert">{error}</div>}
      {data.old_sessions.map((session) => (
        <section className="active-banner" key={session.id}>
          <div>A fermentation is open on the old worksheet{session.started_at ? ` (started ${new Date(session.started_at).toLocaleDateString()})` : ""}. Move it here with its readings and notes.</div>
          <div className="button-row">
            <button className="primary" disabled={busy} onClick={() => run(() => apiFetch(`/lab/batches/from-fermentation/${session.id}`, { method: "POST" }))}>Move it here</button>
            <Link className="tool-button" href={`/ferment/${session.id}`}>Open the old one</Link>
          </div>
        </section>
      ))}
      {fermenting.length > 0
        ? list(fermenting, "Fermenting now")
        : <div className="recipe-table brew-table"><div className="empty-row">Nothing is fermenting. A batch shows up here when you tick the yeast pitch on brew day, when its first reading arrives, or when you add it below.</div></div>}

      <section className="card compact-card ferment-start" aria-labelledby="start-heading">
        <h2 id="start-heading">Put a batch in a fermenter</h2>
        {data.waiting.length === 0 ? <p className="muted">No batches are waiting. Open a recipe and press Start brew day to make one.</p> : (
          <form className="bd-log" onSubmit={start}>
            <select aria-label="Batch" value={batch} onChange={(event) => setBatch(event.target.value)} required>
              <option value="">Pick a batch</option>
              {data.waiting.map((item) => <option key={item.id} value={item.id}>{item.recipe_name ? `${item.recipe_name}: ` : ""}{item.label}</option>)}
            </select>
            <input aria-label="Fermenter number" placeholder="Fermenter no." maxLength={40} value={fermenter} onChange={(event) => setFermenter(event.target.value)} />
            <button type="submit" className="tool-button primary-tool" disabled={busy || !batch}>Start fermentation</button>
          </form>
        )}
        {formError && <p className="field-error" role="alert">{formError}</p>}
      </section>

      {finished.length > 0 && <><h2 className="ferment-heading">Ready to package <span className="muted">{finished.length}</span></h2>{list(finished, "Ready to package")}</>}
    </div>
  );
}
