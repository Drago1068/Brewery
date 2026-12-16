"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { apiFetch } from "@/lib/api";
import type { Ingredient } from "@/lib/designer";
import { formatGravity, loadGravityUnit, saveGravityUnit, type GravityUnit } from "@/lib/gravity";
import {
  ingredientRows,
  litersToGallons,
  sortFindings,
  statusLabel,
  type Checks,
  type RecipeDesign,
} from "@/lib/recipe";

function estimate(value: string | undefined, places: number) {
  const number = Number(value);
  return value === undefined || !Number.isFinite(number) ? "Not calculated" : number.toFixed(places);
}

export default function RecipePage() {
  const { id } = useParams<{ id: string }>();
  const [design, setDesign] = useState<RecipeDesign>();
  const [checks, setChecks] = useState<Checks>();
  const [catalog, setCatalog] = useState<Ingredient[]>([]);
  const [error, setError] = useState("");
  // Only shown after the data loads on the client, so the server render never reads storage.
  const [gravityUnit, setGravityUnit] = useState<GravityUnit>(() =>
    loadGravityUnit(typeof window === "undefined" ? undefined : window.localStorage),
  );

  useEffect(() => {
    Promise.all([
      apiFetch<RecipeDesign>(`/recipe-designs/${id}`),
      apiFetch<Checks>(`/recipe-versions/${id}/checks`),
      apiFetch<Ingredient[]>("/ingredients"),
    ])
      .then(([loadedDesign, loadedChecks, loadedCatalog]) => {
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
