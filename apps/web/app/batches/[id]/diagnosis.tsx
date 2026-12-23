"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import type { BatchDiagnosis } from "@/lib/diagnosis";
import { InfoTip } from "@/app/components/info-tip";

const TOPIC: Record<string, string> = {
  efficiency: "Efficiency", volume: "Volume", attenuation: "Attenuation", fermentation: "Fermentation",
  flavor: "Flavor", aroma: "Aroma", appearance: "Appearance", mouthfeel: "Mouthfeel", water: "Water",
  process: "Process", record: "Record",
};

/** Why the batch came out as it did, and a drafted next version. The draft opens in
 * the recipe editor; nothing changes until it is saved there. */
export function DiagnosisCard({ batchId, versionId }: { batchId: string; versionId: string }) {
  const [items, setItems] = useState<BatchDiagnosis[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<BatchDiagnosis[]>(`/lab/batches/${batchId}/diagnoses`)
      .then(setItems)
      .catch((cause: Error) => setError(cause.message));
  }, [batchId]);

  async function ask() {
    setError("");
    setBusy(true);
    try {
      const created = await apiFetch<BatchDiagnosis>(`/lab/batches/${batchId}/diagnoses`, { method: "POST" });
      setItems((current) => [created, ...current]);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "The diagnosis could not be made.");
    } finally {
      setBusy(false);
    }
  }

  const latest = items[0];
  const applies = latest?.draft.filter((change) => change.applies).length ?? 0;
  return (
    <section className="card" aria-labelledby="diagnosis-heading">
      <div className="section-heading">
        <div><div className="eyebrow">AI · what happened and what to change</div><h2 id="diagnosis-heading">Diagnosis <InfoTip topic="diagnosis" label="diagnosis" /></h2></div>
        <button className="secondary dark" onClick={ask} disabled={busy}>{busy ? "Diagnosing… (up to a minute)" : latest ? "Diagnose again" : "Diagnose this batch"}</button>
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
      {!latest && !error && <p className="muted">Reads planned vs actual, brew-day readings, the Tilt log, your tastings and your rating, explains the result and drafts up to five changes for the next version. Best after packaging and a first tasting.</p>}
      {latest && (
        <div className="ai-review">
          <p>{latest.diagnosis.summary}</p>
          {latest.diagnosis.findings.length > 0 && <>
            <h3>What happened</h3>
            <ol className="suggestions">
              {latest.diagnosis.findings.map((f, index) => (
                <li key={index}>
                  <strong>{TOPIC[f.topic] ?? f.topic}: {f.observed}</strong> <span className={`confidence ${f.confidence}`}>{f.confidence} confidence</span>
                  <div>Likely cause: {f.likely_cause}</div>
                  <div className="muted">{f.evidence}</div>
                </li>
              ))}
            </ol>
          </>}
          {latest.draft.length > 0 && <>
            <h3>Next version draft</h3>
            <ol className="suggestions">
              {latest.draft.map((change, index) => (
                <li key={index}>
                  <strong>{change.change}</strong> <span className={`confidence ${change.confidence}`}>{change.confidence} confidence</span>
                  <div className="muted">{change.why}</div>
                  {!change.applies && <div className="muted small">Do by hand{change.problem ? ` · ${change.problem}` : ""}</div>}
                </li>
              ))}
            </ol>
            {latest.accepted_version_id
              ? <p>Saved as a new version. <Link href={`/recipes/${latest.accepted_version_id}`}>Open it</Link></p>
              : <Link className="button-link" href={`/recipes/${versionId}/edit?diagnosis=${latest.id}`}>Open draft in recipe editor{applies ? ` (${applies} change${applies === 1 ? "" : "s"} filled in)` : ""}</Link>}
          </>}
          {latest.diagnosis.measure_next_time.length > 0 && <><h3>Measure next time</h3><ul>{latest.diagnosis.measure_next_time.map((s) => <li key={s}>{s}</li>)}</ul></>}
          <p className="muted small">{new Date(latest.created_at).toLocaleString()} · {latest.model}{items.length > 1 ? ` · ${items.length - 1} earlier diagnos${items.length > 2 ? "es" : "is"}` : ""}</p>
        </div>
      )}
    </section>
  );
}
