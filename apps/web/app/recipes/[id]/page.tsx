"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { apiFetch } from "@/lib/api";
import type { Ingredient } from "@/lib/designer";
import { measuredResults, parseGravity, type Batch } from "@/lib/lab";
import { formatGravity, loadGravityUnit, saveGravityUnit, type GravityUnit } from "@/lib/gravity";
import {
  ingredientRows,
  litersToGallons,
  sortFindings,
  statusLabel,
  type Checks,
  type RecipeDesign,
} from "@/lib/recipe";

import { AiReview } from "./ai-review";
import { TasteTarget } from "./taste-target";

function estimate(value: string | undefined, places: number) {
  const number = Number(value);
  return value === undefined || !Number.isFinite(number) ? "Not calculated" : number.toFixed(places);
}

export default function RecipePage() {
  const { id } = useParams<{ id: string }>();
  const [design, setDesign] = useState<RecipeDesign>();
  const [checks, setChecks] = useState<Checks>();
  const [catalog, setCatalog] = useState<Ingredient[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [error, setError] = useState("");
  const [batchError, setBatchError] = useState("");
  const [busy, setBusy] = useState(false);
  // Only shown after the data loads on the client, so the server render never reads storage.
  const [gravityUnit, setGravityUnit] = useState<GravityUnit>(() =>
    loadGravityUnit(typeof window === "undefined" ? undefined : window.localStorage),
  );

  useEffect(() => {
    Promise.all([
      apiFetch<RecipeDesign>(`/recipe-designs/${id}`),
      apiFetch<Checks>(`/recipe-versions/${id}/checks`),
      apiFetch<Ingredient[]>("/ingredients"),
      apiFetch<Batch[]>(`/lab/batches?recipe_version_id=${id}`),
    ])
      .then(([loadedDesign, loadedChecks, loadedCatalog, loadedBatches]) => {
        setBatches(loadedBatches);
        setDesign(loadedDesign);
        setChecks(loadedChecks);
        setCatalog(loadedCatalog);
      })
      .catch((cause: Error) => setError(cause.message));
  }, [id]);

  function chooseGravityUnit(unit: GravityUnit) {
    setGravityUnit(unit);
    saveGravityUnit(window.localStorage, unit);
  }

  async function logBatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    setBatchError("");
    try {
      const gallons = text("volume_gal");
      const body = {
        recipe_version_id: id,
        label: text("label"),
        brew_date: text("brew_date") || null,
        og: parseGravity(text("og"), gravityUnit, "OG"),
        fg: parseGravity(text("fg"), gravityUnit, "FG"),
        fermenter_volume_liters: gallons ? (Number(gallons) * 3.785411784).toFixed(3) : null,
        notes: text("notes") || null,
      };
      setBusy(true);
      const created = await apiFetch<Batch>("/lab/batches", { method: "POST", body: JSON.stringify(body) });
      setBatches((current) => [...current, created]);
      formElement.reset();
    } catch (cause) {
      setBatchError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (error) return <div className="page-shell recipe-page"><div className="alert error" role="alert">{error}</div><Link href="/">Back to recipes</Link></div>;
  if (!design || !checks) return <div className="page-shell recipe-page"><p>Loading recipe…</p></div>;

  const calc = design.calculations;
  const problems = checks.summary.high + checks.summary.low + checks.summary.missing;
  return (
    <div className="page-shell recipe-page">
      <section className="hero compact-hero">
        <div>
          <div className="eyebrow"><Link href="/">Recipes</Link> · v{design.version_number}</div>
          <h1>{design.name}</h1>
          <p className="lede">
            {checks.style ? `${checks.style.code} ${checks.style.name} (${checks.style.guide})` : "No style matched"} · {litersToGallons(design.batch_size_liters)} gal batch
          </p>
        </div>
      </section>

      <section className="card">
        <div className="section-heading">
          <div><div className="eyebrow">Calculated by this app</div><h2>Numbers</h2></div>
          <label className="unit-toggle">Gravity in<select aria-label="Gravity unit" value={gravityUnit} onChange={(event) => chooseGravityUnit(event.target.value as GravityUnit)}><option value="sg">Specific gravity</option><option value="plato">°Plato</option></select></label>
        </div>
        <div className="metric-grid">
          <div><span>OG</span><strong>{formatGravity(calc.og, gravityUnit)}</strong></div>
          <div><span>FG estimate</span><strong>{formatGravity(calc.fg_estimate, gravityUnit)}</strong></div>
          <div><span>ABV estimate</span><strong>{estimate(calc.abv_percent_estimate, 1)}%</strong></div>
          <div><span>IBU estimate</span><strong>{estimate(calc.ibu_estimate, 1)}</strong></div>
          <div><span>Color</span><strong>{estimate(calc.color_srm_estimate, 1)} SRM</strong></div>
          <div><span>Total water</span><strong>{calc.total_liquor_liters ? `${litersToGallons(calc.total_liquor_liters)} gal` : "Not calculated"}</strong></div>
        </div>
      </section>

      <section className="card" aria-labelledby="checks-heading">
        <div className="section-heading">
          <div><div className="eyebrow">Recipe checks</div><h2 id="checks-heading">{problems === 0 ? "Nothing to fix" : `${problems} to look at`}</h2></div>
        </div>
        <ul className="check-list">
          {sortFindings(checks.findings).map((finding) => (
            <li key={finding.check} className={`check-row ${finding.status}`}>
              <span className="check-status">{statusLabel(finding.status)}</span>
              <span>{finding.message}</span>
            </li>
          ))}
        </ul>
      </section>

      <AiReview versionId={id} />

      <TasteTarget versionId={id} />

      <section className="card" aria-labelledby="batches-heading">
        <div className="section-heading"><div><div className="eyebrow">Lab</div><h2 id="batches-heading">Batches</h2></div></div>
        {batches.length > 0 && <div className="availability-table batch-table">
          {batches.map((batch) => {
            const result = measuredResults(batch.og, batch.fg);
            return (
              <div key={batch.id}>
                <strong><Link href={`/batches/${batch.id}`}>{batch.label}</Link></strong>
                <span>{batch.brew_date ?? "No date"}</span>
                <span>OG {formatGravity(batch.og, gravityUnit)} · FG {formatGravity(batch.fg, gravityUnit)}</span>
                <span>{result ? `${result.attenuation.toFixed(0)}% att. · ${result.abv.toFixed(1)}% ABV` : ""}</span>
              </div>
            );
          })}
        </div>}
        <form className="batch-form" onSubmit={logBatch}>
          <label>Batch name<input name="label" required maxLength={160} placeholder="Batch 1" /></label>
          <label>Brew date<input name="brew_date" type="date" /></label>
          <label>OG ({gravityUnit === "plato" ? "°P" : "SG"})<input name="og" inputMode="decimal" placeholder={gravityUnit === "plato" ? "15.5" : "1.062"} /></label>
          <label>FG ({gravityUnit === "plato" ? "°P" : "SG"})<input name="fg" inputMode="decimal" placeholder={gravityUnit === "plato" ? "3.0" : "1.012"} /></label>
          <label>Into fermenter (gal)<input name="volume_gal" type="number" min="0.1" step="0.1" /></label>
          <label className="full">Notes<input name="notes" maxLength={4000} /></label>
          {batchError && <p className="field-error full" role="alert">{batchError}</p>}
          <button className="primary" disabled={busy}>Log batch</button>
        </form>
      </section>

      <section className="card">
        <div className="section-heading"><div><div className="eyebrow">Bill of materials</div><h2>Ingredients</h2></div></div>
        <div className="availability-table ingredient-table">
          {ingredientRows(design.ingredients, catalog).map((row) => (
            <div key={row.key}><strong>{row.name}</strong><span>{row.amount}</span><span>{row.use}</span></div>
          ))}
        </div>
      </section>
    </div>
  );
}
