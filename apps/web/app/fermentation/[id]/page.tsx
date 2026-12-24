"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { parseEntry, type Units } from "@/lib/brewday";
import { guide } from "@/lib/brewGuide";
import { basisText, dailyLog, fermenterName, finishText, formatDrop, logTime, STATUS, warningTexts, type FermentDetail } from "@/lib/fermenting";
import { formatGravity, loadGravityUnit } from "@/lib/gravity";
import { measuredResults } from "@/lib/lab";
import { formatTemp, tempLabel } from "@/lib/process";
import { clientStorage, loadTempUnit, loadUnits } from "@/lib/settings";
import { FermentationChart } from "@/app/components/fermentation-chart";
import { InfoTip } from "@/app/components/info-tip";
import { LearnCard } from "@/app/components/learn-card";
import { GuideNote } from "@/app/batches/[id]/brew-day/parts";

import { TiltPanel } from "./tilt";

export default function FermentationLogPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [detail, setDetail] = useState<FermentDetail>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [units] = useState<Units>(() => {
    const storage = clientStorage();
    return { gravity: loadGravityUnit(storage), volumes: loadUnits(storage), temps: loadTempUnit(storage) };
  });
  const [gravity, setGravity] = useState("");
  const [temperature, setTemperature] = useState("");
  const [takenAt, setTakenAt] = useState("");
  const [note, setNote] = useState("");
  const [fermenter, setFermenter] = useState<string>();
  const [final, setFinal] = useState("");
  const [all, setAll] = useState(false);

  const url = `/lab/batches/${id}`;
  const load = useCallback(async () => {
    const next = await apiFetch<FermentDetail>(`${url}/fermentation`);
    setDetail(next);
    setNow(Date.now());
  }, [url]);
  useEffect(() => {
    const refresh = () => load().catch((cause: Error) => {
      if (cause instanceof ApiError && cause.status === 401) router.replace("/login");
      else setError(cause.message);
    });
    void refresh();
    const timer = window.setInterval(refresh, 5 * 60_000);
    return () => window.clearInterval(timer);
  }, [load, router]);

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setError("");
    try {
      await action();
      await load();
      return true;
    } catch (cause) {
      setError((cause as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }
  const patch = (body: Record<string, unknown>) => run(() => apiFetch(url, { method: "PATCH", body: JSON.stringify(body) }));

  async function addReading(event: FormEvent) {
    event.preventDefault();
    const saved = await run(async () => {
      const body = {
        gravity: parseEntry("fg", gravity, units),
        temperature_c: parseEntry("pitch_temperature_c", temperature, units),
        taken_at: takenAt ? new Date(takenAt).toISOString() : null,
        comment: note.trim() || null,
      };
      if (temperature.trim() && body.temperature_c === null) throw new Error("Temperature must be a number");
      await apiFetch(`${url}/readings`, { method: "POST", body: JSON.stringify(body) });
    });
    if (saved) { setGravity(""); setTemperature(""); setTakenAt(""); setNote(""); }
  }
  async function saveFinal(event: FormEvent) {
    event.preventDefault();
    let fg: string | null;
    try {
      fg = parseEntry("fg", final, units);
    } catch (cause) {
      setError((cause as Error).message);
      return;
    }
    if (fg) await patch({ fg });
  }
  async function saveFermenter(event: FormEvent) {
    event.preventDefault();
    if (await patch({ fermenter: (fermenter ?? "").trim() || null })) setFermenter(undefined);
  }

  if (!detail) return <div className="page-shell compact-page">{error ? <><div className="alert error" role="alert">{error}</div><Link href="/fermentation">Back to Fermentation</Link></> : <p className="muted">Loading fermentation…</p>}</div>;

  const result = measuredResults(detail.og, detail.fg ?? detail.gravity);
  const open = detail.stage === "fermenting" || detail.stage === "brewing";
  const warnings = warningTexts(detail);
  const temperatureGuide = detail.warnings.some((code) => code === "too_warm" || code === "too_cold") && detail.schedule && detail.temperature_c
    ? guide("ferment_temperature", Number(detail.temperature_c), {
        target: detail.schedule.temperature_c, units, grainKg: null, strikeLiters: null, preboilLiters: null,
        postboilLiters: null, fermenterLiters: null, boilOffPerMinute: null, entries: {}, targets: {},
      })
    : null;
  const shown = [...(all ? detail.readings : dailyLog(detail.readings))].reverse();
  const hidden = detail.readings.length - shown.length;
  const imported = detail.readings.filter((r) => r.source === "import").length;

  return (
    <div className="page-shell compact-page ferment-page">
      <p className="small"><Link href="/fermentation">Fermentation</Link> / <Link href={`/batches/${id}`}>{detail.recipe_name} v{detail.version_number}</Link></p>
      <div className="list-head">
        <h1>{detail.label} <strong className={`ferment-status ${STATUS[detail.status].tone}`}>{detail.stage === "packaged" ? "Packaged" : STATUS[detail.status].label}</strong></h1>
        <form className="fermenter-form" onSubmit={saveFermenter}>
          <label htmlFor="fermenter">Fermenter no.</label>
          <input id="fermenter" maxLength={40} placeholder="1, FV2…" value={fermenter ?? detail.fermenter ?? ""} onChange={(event) => setFermenter(event.target.value)} />
          {fermenter !== undefined && fermenter.trim() !== (detail.fermenter ?? "") && <button className="tool-button primary-tool" disabled={busy}>Save</button>}
        </form>
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}

      <div className="vitals bd-vitals">
        <div><span>Gravity</span><strong>{detail.fg ? formatGravity(detail.fg, units.gravity) : detail.gravity ? formatGravity(detail.gravity, units.gravity) : "–"}</strong></div>
        <div><span>Last 24 h</span><strong>{open && detail.drop_24h !== null ? `Down ${formatDrop(detail, units.gravity)}` : "–"}</strong></div>
        <div><span>Temperature</span><strong>{formatTemp(detail.temperature_c, units.temps, 1)}</strong></div>
        <div><span>Attenuation</span><strong>{result ? `${result.attenuation.toFixed(0)}%` : "–"}</strong></div>
        <div><span>ABV now</span><strong>{result ? `${result.abv.toFixed(1)}%` : "–"}</strong></div>
        <div><span>Day</span><strong>{detail.days === null || !open ? "–" : Math.floor(detail.days) + 1}</strong></div>
      </div>

      {open && (
        <section className="card compact-card" aria-labelledby="forecast-heading">
          <h2 id="forecast-heading">Forecast <InfoTip topic="fermentForecast" label="the forecast" /></h2>
          {detail.status === "stable" ? (
            <p className="ferment-headline">Gravity has been flat for 2 days near the expected finish. Take a meter reading, then record the final gravity below.</p>
          ) : (
            <p className="ferment-headline">{detail.status === "stalled" ? "" : "Finish: "}<strong>{finishText(detail, now)}</strong>{detail.expected_fg && detail.status !== "stalled" ? <> at about <strong>{formatGravity(detail.expected_fg, units.gravity)}</strong></> : null}</p>
          )}
          {detail.status !== "stable" && detail.status !== "stalled" && <p className="small muted">{basisText(detail)}</p>}
          {detail.schedule && <p className="small">Today&apos;s step in the recipe: {detail.schedule.name}, {formatTemp(detail.schedule.temperature_c, units.temps)}</p>}
          {warnings.map((warning) => (
            <div className="bd-guide warn" key={warning.title}><b>{warning.title}</b><ul>{warning.todo.map((item) => <li key={item}>{item}</li>)}</ul></div>
          ))}
          <GuideNote guide={temperatureGuide} />
        </section>
      )}

      {detail.readings.length > 1 && (
        <section className="card compact-card" aria-label="Fermentation chart">
          <FermentationChart detail={detail} units={units} />
          {detail.tilt_offset_points !== 0 && <p className="small muted">Your Tilt reads {Math.abs(detail.tilt_offset_points).toFixed(0)} points {detail.tilt_offset_points < 0 ? "higher" : "lower"} than your meter, so the numbers above, the chart and the forecast shift it to match. The log shows what the Tilt sent.</p>}
        </section>
      )}

      <LearnCard path={`batches/${id}`} title="Learn at this stage" />

      {detail.stage !== "packaged" && (
        <section className="card compact-card" aria-labelledby="add-heading">
          <h2 id="add-heading">Add a reading by hand <InfoTip topic="gravityReading" label="gravity readings" /></h2>
          <form className="ferment-form" onSubmit={addReading}>
            <label>Gravity ({units.gravity === "plato" ? "°P" : "SG"})<input inputMode="decimal" value={gravity} onChange={(event) => setGravity(event.target.value)} /></label>
            <label>Beer temp ({tempLabel(units.temps)})<input inputMode="decimal" value={temperature} onChange={(event) => setTemperature(event.target.value)} /></label>
            <label>When (blank is now)<input type="datetime-local" value={takenAt} onChange={(event) => setTakenAt(event.target.value)} /></label>
            <label className="wide">Note<input maxLength={500} placeholder="Dry hopped, dumped trub…" value={note} onChange={(event) => setNote(event.target.value)} /></label>
            <button type="submit" className="tool-button primary-tool" disabled={busy || (!gravity.trim() && !temperature.trim())}>Add reading</button>
          </form>
        </section>
      )}

      {detail.stage !== "packaged" && (
        <TiltPanel batchId={id} imported={imported} connected={detail.readings.some((r) => r.source === "tilt")} onChange={load} />
      )}

      <section className="card compact-card" aria-labelledby="log-heading">
        <div className="section-heading">
          <h2 id="log-heading">Log <span className="muted small">{detail.readings.length} readings</span></h2>
          {(hidden > 0 || all) && <button type="button" className="tool-button" onClick={() => setAll(!all)}>{all ? "One Tilt reading a day" : "Show every reading"}</button>}
        </div>
        {detail.readings.length === 0 ? <p className="muted">No readings yet.</p> : (
          <div className="ferment-log-scroll">
            <table className="ferment-log">
              <thead><tr><th>When</th><th>Fermenter</th><th>Gravity</th><th>Temp</th><th>From</th><th><span className="sr-only">Remove</span></th></tr></thead>
              <tbody>
                {shown.map((reading) => (
                  <tr key={reading.id}>
                    <td>{logTime(reading.taken_at)}</td>
                    <td>{reading.fermenter ?? "–"}</td>
                    <td><strong>{reading.gravity ? formatGravity(reading.gravity, units.gravity) : "–"}</strong></td>
                    <td>{formatTemp(reading.temperature_c, units.temps, 1)}</td>
                    <td>{reading.device ?? reading.source}{reading.comment && <small className="log-note">{reading.comment}</small>}</td>
                    <td>{reading.source === "manual" && detail.stage !== "packaged" && <button type="button" className="bd-remove" aria-label={`Remove the reading from ${logTime(reading.taken_at)}`} disabled={busy} onClick={() => run(() => apiFetch(`${url}/readings/${reading.id}`, { method: "DELETE" }))}>×</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {detail.stage !== "packaged" && (
        <section className="card compact-card" aria-labelledby="final-heading">
          <h2 id="final-heading">Final gravity</h2>
          {detail.fg ? (
            <>
              <p>Recorded at <strong>{formatGravity(detail.fg, units.gravity)}</strong>. {fermenterName(detail.fermenter)} is ready to package.</p>
              <div className="button-row">
                <Link className="tool-button primary-tool" href={`/batches/${id}`}>Package and review</Link>
                <button type="button" className="tool-button" disabled={busy} onClick={() => patch({ fg: null })}>Still fermenting</button>
              </div>
            </>
          ) : (
            <form className="bd-log" onSubmit={saveFinal}>
              <input aria-label="Final gravity" inputMode="decimal" placeholder={units.gravity === "plato" ? "FG °P" : "FG SG"} value={final} onChange={(event) => setFinal(event.target.value)} />
              <button type="submit" className="tool-button" disabled={busy || !final.trim()}>Fermentation is done</button>
              <span className="small muted">Two meter readings 3 days apart that match mean it is finished.</span>
            </form>
          )}
        </section>
      )}
    </div>
  );
}
