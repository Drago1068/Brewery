"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import { compareRows, type Comparison } from "@/lib/compare";
import type { GravityUnit } from "@/lib/gravity";
import { stars } from "@/lib/lab";
import { clientStorage, loadUnits } from "@/lib/settings";
import { InfoTip } from "@/app/components/info-tip";

/** This batch beside the best batch of the same recipe, or one the brewer picks. */
export function CompareCard({ batchId, gravityUnit }: { batchId: string; gravityUnit: GravityUnit }) {
  const [data, setData] = useState<Comparison>();
  const [withBatch, setWithBatch] = useState("");
  const [error, setError] = useState("");
  const [units] = useState(() => loadUnits(clientStorage()));

  useEffect(() => {
    const query = withBatch ? `?with_batch=${withBatch}` : "";
    apiFetch<Comparison>(`/lab/batches/${batchId}/compare${query}`)
      .then(setData)
      .catch((cause: Error) => setError(cause.message));
  }, [batchId, withBatch]);

  if (error) return <section className="card"><p className="field-error" role="alert">{error}</p></section>;
  if (!data || data.choices.length === 0) return null;
  const { batch, other } = data;
  const rows = other ? compareRows(batch, other, gravityUnit, units) : [];
  const heading = !other
    ? "No rated batch to compare with yet"
    : data.other_is_best
      ? `Best batch so far: ${other.label}`
      : `Compared with ${other.label}`;

  return (
    <section className="card compare-card" aria-labelledby="compare-heading">
      <div className="section-heading">
        <div><div className="eyebrow">Lab · same recipe</div><h2 id="compare-heading">{heading} <InfoTip topic="compare" label="compare" /></h2></div>
        <label className="compare-pick">Compare with
          <select value={withBatch || other?.batch_id || ""} onChange={(event) => setWithBatch(event.target.value)}>
            {!other && <option value="">Pick a batch</option>}
            {data.choices.map((choice) => (
              <option key={choice.batch_id} value={choice.batch_id}>
                {choice.label} · v{choice.version_number}{choice.rating ? ` · ${stars(choice.rating)}` : ""}
              </option>
            ))}
          </select>
        </label>
      </div>
      {data.this_is_best && <p className="best-note">This is your best batch of this recipe so far.</p>}
      {!other && <p className="muted">Rate a batch (Package &amp; review) or score a tasting, and the best one shows here.</p>}
      {other && <>
        <div className="compare-table" role="table" aria-label="Batch comparison">
          <div className="compare-row compare-head" role="row">
            <span />
            <strong>This · {batch.label}</strong>
            <strong><Link href={`/batches/${other.batch_id}`}>{other.label}</Link>{data.other_is_best ? " ★ best" : ""}</strong>
          </div>
          {rows.map((row) => (
            <div key={row.label} className={row.differs ? "compare-row differs" : "compare-row"} role="row">
              <span>{row.label}</span><span>{row.mine}</span><span>{row.other}</span>
            </div>
          ))}
        </div>
        {other.review && <p className="muted small">{other.label} review: {other.review}</p>}
        <h3>Recipe changes from {other.label} (v{other.version_number}) to this batch (v{batch.version_number})</h3>
        {batch.version_id === other.version_id
          ? <p className="muted">Same recipe version. Differences come from the brew day and fermentation.</p>
          : data.recipe_changes.length === 0
            ? <p className="muted">No recipe changes recorded between these versions.</p>
            : <ul className="change-list">{data.recipe_changes.map((change) => <li key={change.text}>{change.text}</li>)}</ul>}
      </>}
    </section>
  );
}
