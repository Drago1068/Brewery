"use client";

import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import { formatGravity, type GravityUnit } from "@/lib/gravity";
import { cToF, chartPoints, measuredResults, readingTrend, type Reading } from "@/lib/lab";
import { InfoTip } from "@/app/components/info-tip";

const W = 600;
const H = 160;

/** Tilt readings for a batch, and the link to paste into the Tilt app. */
export function TiltCard({ batchId, og, gravityUnit }: { batchId: string; og: string | null; gravityUnit: GravityUnit }) {
  const [readings, setReadings] = useState<Reading[]>([]);
  const [link, setLink] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const load = () =>
      apiFetch<Reading[]>(`/lab/batches/${batchId}/readings`)
        .then(setReadings)
        .catch((cause: Error) => setError(cause.message));
    load();
    const timer = window.setInterval(load, 5 * 60_000);
    return () => window.clearInterval(timer);
  }, [batchId]);

  async function showLink(renew = false) {
    setError("");
    try {
      const { path } = await apiFetch<{ path: string }>(`/lab/batches/${batchId}/tilt-link${renew ? "?renew=true" : ""}`, { method: "POST" });
      setLink(window.location.origin + path);
      setCopied(false);
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  async function copy() {
    await navigator.clipboard?.writeText(link);
    setCopied(true);
  }

  const trend = readingTrend(readings);
  const latest = trend.latest;
  const attenuation = latest?.gravity ? measuredResults(og, latest.gravity) : null;
  const gravityLine = chartPoints(readings, (r) => (r.gravity === null ? null : Number(r.gravity)), W, H);
  const tempLine = chartPoints(readings, (r) => (r.temperature_c === null ? null : Number(r.temperature_c)), W, H);

  return (
    <section className="card" aria-labelledby="tilt-heading">
      <div className="section-heading">
        <div><div className="eyebrow">Fermentation</div><h2 id="tilt-heading">Tilt readings <InfoTip topic="tilt" label="Tilt readings" /></h2></div>
        {!link && <button className="secondary dark" onClick={() => showLink()}>{readings.length ? "Show logging link" : "Connect a Tilt"}</button>}
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
      {link && (
        <div className="tilt-link">
          <p>In the Tilt app&apos;s logging settings, turn on <strong>Use Custom Cloud URL</strong>, paste this link, and log every 15 minutes or more. The phone running the Tilt app must be able to reach this app (same home network).</p>
          <code>{link}</code>
          <div className="button-row">
            <button className="primary" onClick={copy}>{copied ? "Copied" : "Copy link"}</button>
            <button className="secondary dark" onClick={() => showLink(true)}>Make a new link (old one stops working)</button>
          </div>
        </div>
      )}
      {!readings.length && !link && <p className="muted">No readings yet. Connect a Tilt to log gravity and temperature to this batch automatically.</p>}
      {latest && (
        <>
          <div className="metric-grid tilt-metrics">
            <div><span>Gravity now</span><strong>{formatGravity(latest.gravity, gravityUnit)}</strong></div>
            <div><span>Temperature</span><strong>{latest.temperature_c ? `${cToF(Number(latest.temperature_c)).toFixed(1)}°F` : "-"}</strong></div>
            <div><span>Last 24 h</span><strong>{trend.drop24h === null ? "-" : `-${(trend.drop24h * 1000).toFixed(1)} pts`}</strong></div>
            <div><span>Attenuation so far</span><strong>{attenuation ? `${attenuation.attenuation.toFixed(0)}%` : "-"}</strong></div>
            <div><span>Status</span><strong>{trend.stable ? "Stable 48 h" : "Fermenting"}</strong></div>
            <div><span>Readings</span><strong>{readings.length}</strong></div>
          </div>
          {gravityLine && (
            <svg className="tilt-chart" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="Gravity and temperature over time">
              <polyline points={tempLine} className="temp-line" />
              <polyline points={gravityLine} className="gravity-line" />
            </svg>
          )}
          <p className="muted small"><span className="legend gravity" /> gravity <span className="legend temp" /> temperature · last reading {new Date(latest.taken_at).toLocaleString()} from {latest.device ?? "device"}</p>
        </>
      )}
    </section>
  );
}
