"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { apiFetch } from "@/lib/api";
import { formatGravity, loadGravityUnit, type GravityUnit } from "@/lib/gravity";
import { TASTER_KEY, clientStorage, loadTempUnit } from "@/lib/settings";
import { CancelBrew } from "@/app/components/cancel-brew";
import {
  SECTIONS,
  draftTotal,
  emptyTasting,
  measuredResults,
  offFlavorLabel,
  tastingPayload,
  type BatchDetail,
  type Section,
  type Tasting,
  type TastingDraft,
  type TastingSource,
} from "@/lib/lab";

import { CompareCard } from "./compare";
import { QaCard } from "./qa-card";
import { DiagnosisCard } from "./diagnosis";
import { PlannedVsActualCard } from "./planned-vs-actual";
import { ReviewCard } from "./review";
import { ExperimentCard } from "@/app/components/experiment-card";
import { FermentationCard } from "@/app/components/fermentation-card";
import { InfoTip } from "@/app/components/info-tip";
import { LearnCard } from "@/app/components/learn-card";

const SOURCE_LABELS: Record<TastingSource, string> = { self: "My tasting", panel: "Panel", competition: "Competition" };

function today() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export default function BatchPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [detail, setDetail] = useState<BatchDetail>();
  const [offFlavors, setOffFlavors] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState<TastingDraft>(() =>
    emptyTasting(today(), typeof window === "undefined" ? "" : window.localStorage.getItem(TASTER_KEY) ?? ""),
  );
  const [gravityUnit] = useState<GravityUnit>(() =>
    loadGravityUnit(typeof window === "undefined" ? undefined : window.localStorage),
  );
  const [temps] = useState(() => loadTempUnit(clientStorage()));

  useEffect(() => {
    Promise.all([
      apiFetch<BatchDetail>(`/lab/batches/${id}`),
      apiFetch<{ off_flavors: string[] }>("/lab/vocabulary"),
    ])
      .then(([loaded, vocabulary]) => {
        setDetail(loaded);
        setOffFlavors(vocabulary.off_flavors);
      })
      .catch((cause: Error) => setError(cause.message));
  }, [id]);

  function patch(change: Partial<TastingDraft>) {
    setDraft((current) => ({ ...current, ...change }));
  }
  function setScore(section: Section, value: string) {
    setDraft((current) => ({ ...current, scores: { ...current.scores, [section]: value } }));
  }
  function setComment(section: Section, value: string) {
    setDraft((current) => ({ ...current, comments: { ...current.comments, [section]: value } }));
  }
  function toggleOffFlavor(key: string) {
    setDraft((current) => ({
      ...current,
      off_flavors: current.off_flavors.includes(key)
        ? current.off_flavors.filter((item) => item !== key)
        : [...current.off_flavors, key],
    }));
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    try {
      const body = tastingPayload(draft);
      setBusy(true);
      const saved = await apiFetch<Tasting>(`/lab/batches/${id}/tastings`, { method: "POST", body: JSON.stringify(body) });
      window.localStorage.setItem(TASTER_KEY, draft.taster.trim());
      setDetail((current) => (current ? { ...current, tastings: [...current.tastings, saved] } : current));
      setDraft(emptyTasting(today(), draft.taster.trim()));
    } catch (cause) {
      setFormError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (error) return <div className="page-shell recipe-page"><div className="alert error" role="alert">{error}</div><Link href="/">Back to recipes</Link></div>;
  if (!detail) return <div className="page-shell recipe-page"><p>Loading batch…</p></div>;

  const { batch } = detail;
  const result = measuredResults(batch.og, batch.fg);
  const total = draftTotal(draft);
  const review = (
    <ReviewCard
      key={batch.packaged_on ?? "active"}
      batch={batch}
      gravityUnit={gravityUnit}
      onSaved={(saved) => setDetail((current) => (current ? { ...current, batch: saved } : current))}
    />
  );
  return (
    <div className="page-shell recipe-page batch-page">
      <section className="hero compact-hero">
        <div>
          <div className="eyebrow"><Link href={`/recipes/${batch.recipe_version_id}`}>{detail.recipe_name} · v{detail.version_number}</Link></div>
          <h1>{batch.label}</h1>
          <p className="lede">
            {batch.brew_date ? `Brewed ${batch.brew_date}` : "No brew date"} · OG {formatGravity(batch.og, gravityUnit)} · FG {formatGravity(batch.fg, gravityUnit)}
            {result ? ` · ${result.attenuation.toFixed(0)}% attenuation · ${result.abv.toFixed(1)}% ABV` : ""}
          </p>
          {detail.sensory_target?.summary && <p><strong>Target:</strong> {detail.sensory_target.summary}</p>}
          {!batch.packaged_on && <Link className="button-link" href={`/batches/${batch.id}/brew-day`}>Brew day checklist</Link>}
          {!batch.packaged_on && detail.tastings.length === 0 && (
            <CancelBrew
              what="Removes this batch with its brew-day progress and Tilt readings. The recipe is not touched."
              onConfirm={async (reason) => {
                await apiFetch(`/lab/batches/${batch.id}?reason=${encodeURIComponent(reason)}`, { method: "DELETE" });
                router.push("/brews");
              }}
            />
          )}
        </div>
      </section>

      <ExperimentCard batchId={batch.id} />

      {batch.packaged_on && review}

      {detail.planned_vs_actual && <PlannedVsActualCard data={detail.planned_vs_actual} gravityUnit={gravityUnit} />}

      <CompareCard batchId={batch.id} gravityUnit={gravityUnit} />

      <QaCard batchId={batch.id} recipeName={detail.recipe_name} />

      <FermentationCard batchId={batch.id} units={{ gravity: gravityUnit, temps }} version={`${batch.fg} ${batch.packaged_on}`} />

      {!batch.packaged_on && review}

      {(batch.og || batch.packaged_on || detail.tastings.length > 0) && <DiagnosisCard batchId={batch.id} versionId={batch.recipe_version_id} />}

      <LearnCard path={`batches/${batch.id}`} title="Learn from this batch" />

      <section className="card" aria-labelledby="tastings-heading">
        <div className="section-heading"><div><div className="eyebrow">Lab</div><h2 id="tastings-heading">Tastings <InfoTip topic="tastings" label="tastings" /></h2></div></div>
        {detail.tastings.length === 0 && <p className="muted">No tastings yet.</p>}
        <ul className="check-list">
          {detail.tastings.map((tasting) => (
            <li key={tasting.id} className="tasting-row">
              <span className="check-status">{tasting.total_score ?? "-"}/50</span>
              <div>
                <strong>{tasting.tasted_on} · {tasting.taster}</strong> · {SOURCE_LABELS[tasting.source]}{tasting.competition ? ` (${tasting.competition}${tasting.place ? `, ${tasting.place}` : ""})` : ""}{tasting.blind ? " · blind" : ""}
                {tasting.target_match && <> · on target {tasting.target_match}/5</>}
                {tasting.off_flavors.length > 0 && <div className="off-flavor-line">Off-flavors: {tasting.off_flavors.map(offFlavorLabel).join(", ")}</div>}
                {Object.entries(tasting.comments).map(([section, text]) => <div key={section}><em>{section}:</em> {text}</div>)}
                {tasting.notes && <div>{tasting.notes}</div>}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="card" aria-labelledby="new-tasting-heading">
        <div className="section-heading">
          <div><div className="eyebrow">Scoresheet</div><h2 id="new-tasting-heading">Add a tasting <InfoTip topic="addTasting" label="add a tasting" /></h2></div>
          <span className="version-pill">{total ?? "-"}/50</span>
        </div>
        <form className="tasting-form" onSubmit={save}>
          <div className="segmented" role="radiogroup" aria-label="Who scored it">
            {(Object.keys(SOURCE_LABELS) as TastingSource[]).map((source) => (
              <button type="button" key={source} role="radio" aria-checked={draft.source === source} className={draft.source === source ? "selected" : ""} onClick={() => patch({ source })}>{SOURCE_LABELS[source]}</button>
            ))}
          </div>
          <div className="field-pair">
            <label>Taster<input value={draft.taster} onChange={(event) => patch({ taster: event.target.value })} maxLength={120} required /></label>
            <label>Date<input type="date" value={draft.tasted_on} onChange={(event) => patch({ tasted_on: event.target.value })} required /></label>
          </div>
          {draft.source === "competition" && <div className="field-pair">
            <label>Competition<input value={draft.competition} onChange={(event) => patch({ competition: event.target.value })} maxLength={200} /></label>
            <label>Place<input value={draft.place} onChange={(event) => patch({ place: event.target.value })} maxLength={60} placeholder="2nd, HM" /></label>
            <label>Judge rank<input value={draft.judge_rank} onChange={(event) => patch({ judge_rank: event.target.value })} maxLength={60} /></label>
          </div>}
          <label className="inline-check"><input type="checkbox" checked={draft.blind} onChange={(event) => patch({ blind: event.target.checked })} /> Tasted blind</label>

          {SECTIONS.map((section) => (
            <fieldset key={section.key} className="score-section">
              <legend>{section.label} <small>0-{section.max}</small></legend>
              <input aria-label={`${section.label} score`} inputMode="numeric" type="number" min={0} max={section.max} step={1} value={draft.scores[section.key] ?? ""} onChange={(event) => setScore(section.key, event.target.value)} />
              <textarea aria-label={`${section.label} notes`} rows={2} value={draft.comments[section.key] ?? ""} onChange={(event) => setComment(section.key, event.target.value)} />
            </fieldset>
          ))}

          <fieldset className="off-flavors">
            <legend>Off-flavors</legend>
            {offFlavors.map((key) => (
              <button type="button" key={key} aria-pressed={draft.off_flavors.includes(key)} className={draft.off_flavors.includes(key) ? "chip selected" : "chip"} onClick={() => toggleOffFlavor(key)}>{offFlavorLabel(key)}</button>
            ))}
          </fieldset>

          <label>How close to what you were aiming for?
            <select value={draft.target_match} onChange={(event) => patch({ target_match: event.target.value })}>
              <option value="">Not rated</option>
              <option value="1">1 · Nothing like it</option>
              <option value="2">2</option>
              <option value="3">3 · Partly</option>
              <option value="4">4</option>
              <option value="5">5 · Exactly on target</option>
            </select>
          </label>
          <label>Other notes<textarea rows={2} value={draft.notes} onChange={(event) => patch({ notes: event.target.value })} maxLength={4000} /></label>
          {formError && <p className="field-error" role="alert">{formError}</p>}
          <button className="primary giant" disabled={busy}>Save tasting</button>
        </form>
      </section>
    </div>
  );
}
