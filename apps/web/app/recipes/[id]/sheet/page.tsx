"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { SrmSwatch } from "@/app/components/srm-swatch";
import { apiFetch } from "@/lib/api";
import type { Ingredient } from "@/lib/designer";
import { CARBONATION_METHODS, IONS, cToF, formatTemp, kegPsi, primingGrams, PRIMERS } from "@/lib/process";
import { formatAmount, formatVolume, type DesignLine, type RecipeDesign } from "@/lib/recipe";
import { brewSheetSections, type RecipeCost } from "@/lib/sheet";
import { clientStorage, loadUnits } from "@/lib/settings";

type Design = RecipeDesign & { style_name: string | null; boil_duration_minutes: number | null; notes: string | null };

const STAGE: Record<string, string> = {
  MASH: "Mash", FIRST_WORT: "First wort", BOIL: "Boil", WHIRLPOOL: "Whirlpool", DRY_HOP: "Dry hop",
  FERMENTATION: "Ferment", PACKAGING: "Package", MISCELLANEOUS: "Other",
};

function when(line: DesignLine): string {
  const minutes = line.timing_minutes;
  if (minutes === null || minutes === undefined) return STAGE[line.use_stage] ?? line.use_stage;
  if (line.use_stage === "DRY_HOP" || line.use_stage === "FERMENTATION") {
    return minutes >= 1440 ? `${STAGE[line.use_stage]} ${Number((minutes / 1440).toFixed(1))} d` : `${STAGE[line.use_stage]} ${minutes} min`;
  }
  return `${STAGE[line.use_stage]} ${minutes} min`;
}

const Box = () => <span className="sheet-box" aria-hidden />;

/** BeerSmith-style brew sheet: everything for brew day on one printable page. */
export default function BrewSheet() {
  const { id } = useParams<{ id: string }>();
  const [design, setDesign] = useState<Design>();
  const [catalog, setCatalog] = useState<Ingredient[]>([]);
  const [cost, setCost] = useState<RecipeCost>();
  const [error, setError] = useState("");
  const [units] = useState(() => loadUnits(clientStorage()));

  useEffect(() => {
    Promise.all([apiFetch<Design>(`/recipe-designs/${id}`), apiFetch<Ingredient[]>("/ingredients"), apiFetch<RecipeCost>(`/recipe-versions/${id}/cost`).catch(() => undefined)])
      .then(([loaded, items, priced]) => { setDesign(loaded); setCatalog(items); setCost(priced); })
      .catch((cause: Error) => setError(cause.message));
  }, [id]);

  if (!design) return <div className="page-shell">{error ? <div className="alert error" role="alert">{error}</div> : <p>Loading brew sheet…</p>}</div>;
  const calc = design.calculations;
  const sections = brewSheetSections(design.ingredients, catalog);
  const name = (line: DesignLine) => catalog.find((item) => item.id === line.ingredient_id)?.name ?? "Ingredient";
  const process = design.process;
  const carbonation = process?.carbonation;
  const batchLiters = Number(design.batch_size_liters);
  const og = Number(calc.og);
  const fixed = (value: string | undefined, places: number) => (value === undefined || !Number.isFinite(Number(value)) ? "–" : Number(value).toFixed(places));

  return (
    <div className="page-shell brew-sheet">
      <div className="sheet-actions no-print">
        <Link className="tool-button" href={`/recipes/${id}`}>Back to recipe</Link>
        <button type="button" className="tool-button primary-tool" onClick={() => window.print()}>Print</button>
      </div>
      <header className="sheet-head">
        <div>
          <h1>{design.name} <span className="muted">v{design.version_number}</span></h1>
          <p>{design.style_name ?? "No style"} · {process?.equipment?.name ?? "No equipment"} · {formatVolume(design.batch_size_liters, units)} · {design.boil_duration_minutes ?? 60} min boil</p>
        </div>
        <p className="sheet-date">Brew date: ____________</p>
      </header>

      <section className="sheet-targets" aria-label="Targets">
        {[["OG", fixed(calc.og, 3)], ["FG", fixed(calc.fg_estimate, 3)], ["ABV", `${fixed(calc.abv_percent_estimate, 1)}%`], ["IBU", fixed(calc.ibu_estimate, 0)]].map(([label, value]) => (
          <div key={label}><span>{label}</span><strong>{value}</strong><em>Actual ______</em></div>
        ))}
        <div><span>Color</span><strong>{fixed(calc.color_srm_estimate, 1)} SRM <SrmSwatch srm={calc.color_srm_estimate} size={16} /></strong><em>Eff. {fixed(String(Number(calc.brewhouse_efficiency_assumption) * 100), 0)}%</em></div>
      </section>

      <div className="sheet-grid">
        <section aria-label="Water">
          <h2>Water</h2>
          <table><tbody>
            <tr><td>Strike</td><td>{formatVolume(calc.strike_liters, units)} at {formatTemp(calc.strike_temperature_c, units)}</td><td><Box /></td></tr>
            <tr><td>Sparge</td><td>{formatVolume(calc.sparge_liters, units)}</td><td><Box /></td></tr>
            <tr><td>Total</td><td>{formatVolume(calc.total_liquor_liters, units)}</td><td /></tr>
            <tr><td>Pre-boil</td><td>{formatVolume(calc.pre_boil_liters, units)} · actual ____</td><td><Box /></td></tr>
            <tr><td>Post-boil</td><td>{formatVolume(calc.post_boil_liters, units)} · actual ____</td><td><Box /></td></tr>
          </tbody></table>
          {process?.water && (
            <p className="small">Target {process.water.profile_name ?? "water"}: {IONS.filter((ion) => process.water?.target?.[ion.key] != null).map((ion) => `${ion.label} ${Number(process.water?.target?.[ion.key])}`).join(", ")}</p>
          )}
          {sections.water.length > 0 && (
            <table><tbody>{sections.water.map((line, i) => <tr key={i}><td>{name(line)}</td><td>{formatAmount(line.amount, line.unit, units)} · {when(line)}</td><td><Box /></td></tr>)}</tbody></table>
          )}
        </section>

        <section aria-label="Mash">
          <h2>Grain and mash</h2>
          <table><tbody>{sections.grain.map((line, i) => (
            <tr key={i}><td>{name(line)}</td><td>{formatAmount(line.amount, line.unit, units)} · {line.percent}%</td><td><Box /></td></tr>
          ))}</tbody></table>
          <table><tbody>
            {(process?.mash.steps ?? []).map((step, i) => <tr key={i}><td>{step.name}</td><td>{formatTemp(step.temperature_c, units)} · {step.minutes ?? "–"} min</td><td><Box /></td></tr>)}
            {process?.mash.ph && <tr><td>Mash pH</td><td>target {process.mash.ph} · actual ____</td><td /></tr>}
          </tbody></table>
        </section>

        <section aria-label="Boil">
          <h2>Boil and hops</h2>
          <table><tbody>{sections.boil.map((line, i) => (
            <tr key={i}><td>{name(line)}</td><td>{formatAmount(line.amount, line.unit, units)}{line.hop_alpha_acid_percent ? ` · ${Number(line.hop_alpha_acid_percent)}% AA` : ""} · {when(line)}</td><td><Box /></td></tr>
          ))}</tbody></table>
        </section>

        <section aria-label="Fermentation">
          <h2>Yeast and fermentation</h2>
          <table><tbody>
            {sections.yeast.map((line, i) => <tr key={i}><td>{name(line)}</td><td>{formatAmount(line.amount, line.unit, units)}{process?.yeast_starter?.use_starter ? ` · ${process.yeast_starter.starter_liters} L starter` : ""}</td><td><Box /></td></tr>)}
            {(process?.fermentation?.steps ?? []).map((step, i) => <tr key={`f${i}`}><td>{step.name}</td><td>{Number(step.days)} d at {formatTemp(step.temperature_c, units)}{step.end_temperature_c ? ` → ${formatTemp(step.end_temperature_c, units)}` : ""}</td><td><Box /></td></tr>)}
            {sections.later.map((line, i) => <tr key={`l${i}`}><td>{name(line)}</td><td>{formatAmount(line.amount, line.unit, units)} · {when(line)}</td><td><Box /></td></tr>)}
          </tbody></table>
          {carbonation && (
            <p className="small">
              {CARBONATION_METHODS.find((m) => m.key === carbonation.method)?.label}: {Number(carbonation.volumes)} vol
              {carbonation.method === "keg"
                ? ` · ${kegPsi(Number(carbonation.volumes), cToF(Number(carbonation.temperature_c))).toFixed(1)} psi at ${formatTemp(carbonation.temperature_c, units)}`
                : batchLiters > 0 ? ` · ${primingGrams(batchLiters, Number(carbonation.volumes), cToF(Number(carbonation.temperature_c)), carbonation.primer ?? "corn_sugar").toFixed(0)} g ${PRIMERS.find((p) => p.key === (carbonation.primer ?? "corn_sugar"))?.label.toLowerCase()}` : ""}
            </p>
          )}
          {Number.isFinite(og) && <p className="small">Pitch at ____ {units === "metric" ? "°C" : "°F"} · Packaged ____ · FG ____</p>}
        </section>
      </div>

      {cost && Number(cost.total) > 0 && (
        <p className="small sheet-cost">Ingredient cost ${Number(cost.total).toFixed(2)}{cost.per_pint ? ` · $${Number(cost.per_pint).toFixed(2)} a pint` : ""}{cost.lines_without_price ? ` · ${cost.lines_without_price} without a price` : ""}</p>
      )}
      {design.notes && <section className="sheet-notes"><h2>Notes</h2><p>{design.notes}</p></section>}
      <section className="sheet-notes"><h2>Brew day notes</h2><div className="sheet-lines" /></section>
    </div>
  );
}
