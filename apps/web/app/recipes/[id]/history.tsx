"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { Change } from "@/lib/compare";
import { formatGravity, type GravityUnit } from "@/lib/gravity";
import { stars } from "@/lib/lab";
import { InfoTip } from "@/app/components/info-tip";

type HistoryBatch = { batch_id: string; label: string; brew_date: string | null; og: string | null; fg: string | null; rating: number | null; best_score: number | null; is_best: boolean };
type HistoryVersion = {
  version_id: string;
  version_number: number;
  created_at: string;
  change_note: string | null;
  og: string | null;
  ibu: string | null;
  color_srm: string | null;
  abv_percent: string | null;
  changes: Change[];
  from_diagnosis: { batch_id: string; batch_label: string | null } | null;
  batches: HistoryBatch[];
};

const fixed = (value: string | null, places: number) => (value === null || value === undefined ? "–" : Number(value).toFixed(places));

/** Every version of the recipe, newest first: why it changed, what changed and how it brewed. */
export function HistoryTab({ recipeId, versionId, gravityUnit }: { recipeId: string; versionId: string; gravityUnit: GravityUnit }) {
  const [versions, setVersions] = useState<HistoryVersion[]>();
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<{ versions: HistoryVersion[] }>(`/recipes/${recipeId}/history`)
      .then((body) => setVersions(body.versions))
      .catch((cause: Error) => setError(cause.message));
  }, [recipeId]);

  if (error) return <section className="card compact-card"><p className="field-error" role="alert">{error}</p></section>;
  if (!versions) return <section className="card compact-card"><p className="muted">Loading history…</p></section>;
  return (
    <section className="card compact-card" aria-label="Version history">
      <h3 className="process-heading">Versions <InfoTip topic="history" label="history" /></h3>
      <ol className="version-history">
        {versions.map((version) => (
          <li key={version.version_id} className={version.version_id === versionId ? "vh-item current" : "vh-item"}>
            <div className="vh-head">
              <strong>{version.version_id === versionId ? `v${version.version_number} (this version)` : <Link href={`/recipes/${version.version_id}`}>v{version.version_number}</Link>}</strong>
              <span className="muted">{version.created_at.slice(0, 10)}</span>
            </div>
            {version.change_note && <p className="vh-note">{version.change_note}</p>}
            {version.from_diagnosis && <p className="muted small">Drafted from the AI diagnosis of <Link href={`/batches/${version.from_diagnosis.batch_id}`}>{version.from_diagnosis.batch_label ?? "a batch"}</Link></p>}
            <p className="muted small">OG {formatGravity(version.og, gravityUnit)} · IBU {fixed(version.ibu, 0)} · SRM {fixed(version.color_srm, 1)} · ABV {fixed(version.abv_percent, 1)}%</p>
            {version.changes.length > 0 && <ul className="change-list">{version.changes.map((change) => <li key={change.text}>{change.text}</li>)}</ul>}
            {version.batches.length > 0 && (
              <div className="vh-batches">
                {version.batches.map((batch) => (
                  <Link key={batch.batch_id} href={`/batches/${batch.batch_id}`} className={batch.is_best ? "batch-chip best" : "batch-chip"}>
                    {batch.label}{batch.og ? ` · OG ${formatGravity(batch.og, gravityUnit)}` : ""}{batch.rating ? ` · ${stars(batch.rating)}` : ""}{batch.best_score !== null ? ` · ${batch.best_score}/50` : ""}{batch.is_best ? " · best" : ""}
                  </Link>
                ))}
              </div>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
