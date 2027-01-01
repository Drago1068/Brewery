"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";

import { apiFetch } from "@/lib/api";
import type { Ingredient } from "@/lib/designer";
import { measuredResults, parseGravity, type Batch } from "@/lib/lab";
import type { NeedLine } from "@/lib/stock";
import { formatGravity, loadGravityUnit, saveGravityUnit, type GravityUnit } from "@/lib/gravity";
import {
  formatVolume,
  ingredientRows,
  sortFindings,
  statusLabel,
  type Checks,
  type RecipeDesign,
} from "@/lib/recipe";

import type { StyleName } from "@/lib/aiReview";
import { ADJUST_METRICS, changeNotes, editHref } from "@/lib/recipeAdjust";
import { clientStorage, loadUnits } from "@/lib/settings";

import { InfoTip } from "@/app/components/info-tip";
import { LearnCard } from "@/app/components/learn-card";
import { RecipeStars } from "@/app/components/recipe-stars";

import { AiReview } from "./ai-review";
import { HistoryTab } from "./history";
import { MoveNotes } from "./move-notes";
import { FermentTab, MashTab, WaterTab, YeastTab } from "./process-tabs";
import { RecipeActions } from "./recipe-actions";
import { SaveAs } from "./save-as";
import { StartBrew } from "./start-brew";
import { StyleOptions, StyleSlider } from "./style-slider";
import { TasteTarget } from "./taste-target";
import { BuyStrip, ToBuyTab } from "./to-buy";
import { useTuning } from "./use-tuning";

type Tab = "recipe" | "buy" | "mash" | "ferment" | "water" | "yeast" | "checks" | "batches" | "history" | "target" | "ai";

type RecipeRating = { stars: number | null; batches: { batch_id: string; label: string; version_number: number; stars: number }[] };

/** True on tablets in landscape and desktops, where ingredients sit beside the tabs. */
function useWide(query = "(min-width: 1000px)") {
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const media = window.matchMedia(query);
    const update = () => setWide(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [query]);
  return wide;
}

export default function RecipePage() {
  const { id } = useParams<{ id: string }>();
  const [design, setDesign] = useState<RecipeDesign>();
  const [checks, setChecks] = useState<Checks>();
  const [catalog, setCatalog] = useState<Ingredient[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [needs, setNeeds] = useState<NeedLine[]>();
  const [rating, setRating] = useState<RecipeRating>();
  const [error, setError] = useState("");
  const [batchError, setBatchError] = useState("");
  const [busy, setBusy] = useState(false);
  const [units] = useState(() => loadUnits(clientStorage()));
  const [styles, setStyles] = useState<StyleName[]>([]);
  const tuning = useTuning(id, design, checks, catalog, units);
  const [tab, setTab] = useState<Tab>("recipe");
  const [saving, setSaving] = useState(false);
  const wide = useWide();
  const panel = useRef<HTMLDivElement>(null);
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
        apiFetch<RecipeRating>(`/recipes/${loadedDesign.recipe_id}/rating`).then(setRating).catch(() => undefined);
      })
      .catch((cause: Error) => setError(cause.message));
    apiFetch<StyleName[]>("/styles").then(setStyles).catch(() => undefined);
    apiFetch<{ lines: NeedLine[] }>(`/recipe-versions/${id}/stock`).then((body) => setNeeds(body.lines)).catch(() => undefined);
  }, [id]);

  function openAiReview() {
    setTab("ai");
    panel.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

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
        fermenter_volume_liters: gallons ? (Number(gallons) * (units === "metric" ? 1 : 3.785411784)).toFixed(3) : null,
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

  const tuned = tuning.design ?? design;
  const calc = tuned.calculations;
  // Going on to edit keeps the picked style and what the sliders changed.
  const edit = editHref(id, tuning.style, tuning.steps);
  const ownStyle = checks.style?.name ?? design.style_name ?? "";
  const judged = tuning.checks;
  const judgedStyle = tuning.style || ownStyle;
  const savedAmounts = new Map(ingredientRows(design.ingredients, catalog, units).map((row) => [row.key, row.amount]));
  const problems = checks.summary.high + checks.summary.low + checks.summary.missing;
  const missing = needs?.filter((line) => Number(line.short) > 0).length ?? 0;
  const tabs: [Tab, string][] = [
    ...(wide ? [] : [["recipe", "Recipe"] as [Tab, string]]),
    ["buy", missing ? `To buy (${missing})` : "Inventory"],
    ["mash", "Mash"],
    ["ferment", "Ferment"],
    ["water", "Water"],
    ["yeast", "Yeast"],
    ["checks", problems ? `Checks (${problems})` : "Checks"],
    ["batches", batches.length ? `Batches (${batches.length})` : "Batches"],
    ["history", "History"],
    ["target", "Target"],
    ["ai", "AI review"],
  ];
  const shown: Tab = wide && tab === "recipe" ? "mash" : tab;
  const processProps = tuned.process
    ? { process: tuned.process, calc, batchLiters: Number(design.batch_size_liters) || 0, editHref: edit, units }
    : null;
  const ingredients = (
    <section className="card compact-card" aria-labelledby="ingredients-heading">
      <div className="ingredients-head"><h2 id="ingredients-heading" className="compact-title">Ingredients <InfoTip topic="ingredients" label="ingredients" /></h2><Link className="tool-button" href={edit}>Change ingredients</Link></div>
      <div className="ingredient-list">
        {ingredientRows(tuned.ingredients, catalog, units).map((row) => {
          const before = savedAmounts.get(row.key);
          return <div key={row.key} className={before === row.amount ? undefined : "tuned"}><span className="amt">{row.amount}</span><strong>{row.name}</strong><span className="use">{before !== row.amount && <em>was {before} · </em>}{row.use}</span></div>;
        })}
      </div>
    </section>
  );
  return (
    <div className="page-shell recipe-page compact-page">
      <header className="recipe-head">
        <div className="recipe-title">
          <div className="eyebrow"><Link href="/">Recipes</Link></div>
          <h1>{design.name}</h1>
          {rating && (
            <p className="recipe-rating">
              {rating.stars ? <><RecipeStars rating={rating.stars} /> <span className="muted">from {rating.batches.length} batch{rating.batches.length === 1 ? "" : "es"}</span></> : <span className="muted">Not rated yet: rate or taste a batch</span>}
              <InfoTip topic="recipeStars" label="recipe stars" />
            </p>
          )}
          <p className="muted recipe-facts">
            <label className="style-pick">{judged?.style ? `${judged.style.guide} ${judged.style.code}` : "BJCP style"}
              <select aria-label="Style" value={judgedStyle} onChange={(event) => tuning.pickStyle(event.target.value === ownStyle ? "" : event.target.value)}>
                {!ownStyle && <option value="">No style set</option>}
                <StyleOptions styles={styles} current={ownStyle} />
              </select>
            </label> · <span className="nowrap">{design.batch_size_liters ? formatVolume(design.batch_size_liters, units) : "no batch size"}</span>
            {design.process?.equipment ? <> · <Link href="/equipment">{design.process.equipment.name}</Link></> : null}
          </p>
        </div>
        <StartBrew versionId={id} batches={batches} />
        <RecipeActions recipeId={design.recipe_id} versionId={id} name={design.name} equipmentId={design.equipment_profile_id} editHref={edit} onAiReview={openAiReview} />
      </header>

      <div className="vitals" aria-label="Recipe numbers">
        {ADJUST_METRICS.map(({ key, output }) => {
          const raw = calc[output];
          return <StyleSlider key={key} metric={key} value={raw ? Number(raw) : undefined} range={judged?.style?.ranges?.[key]} unit={gravityUnit} busy={tuning.busy} onMove={tuning.canMove ? (value) => tuning.move({ metric: key, value }) : undefined} />;
        })}
        <div><span>Water<InfoTip topic="waterTotal" label="Water" /></span><strong>{formatVolume(calc.total_liquor_liters, units)}</strong></div>
        <label className="unit-toggle"><span>Gravity<InfoTip topic="gravityUnit" label="gravity unit" /></span><select aria-label="Gravity unit" value={gravityUnit} onChange={(event) => chooseGravityUnit(event.target.value as GravityUnit)}><option value="sg">SG</option><option value="plato">°P</option></select></label>
      </div>
      <p className="small muted vitals-note">{judged?.style ? `Green is the ${judged.style.guide} range for ${judged.style.code} ${judged.style.name}.` : "Pick a BJCP style above to see its ranges."} {!tuning.canMove ? "Set the equipment and batch size in Edit to use the sliders." : tuning.result ? "" : tuning.style ? "Your recipe has not changed; move a slider or change the ingredients." : "Move a slider to change the recipe."}</p>
      {tuning.error && <p className="field-error" role="alert">{tuning.error}</p>}
      {tuning.result && (
        <MoveNotes title="Changed, not saved yet" notes={changeNotes(tuning.result.changes, gravityUnit)} footer={saving && <SaveAs name={design.name} style={tuning.style} busy={tuning.busy} onSave={tuning.saveAs} />}>
          <button type="button" className="tool-button" disabled={tuning.busy} onClick={() => { setSaving(false); void tuning.undo(); }}>Undo</button>
          <button type="button" className="tool-button" disabled={tuning.busy} onClick={() => { setSaving(false); void tuning.reset(); }}>Reset</button>
          <button type="button" className="tool-button primary-tool" aria-expanded={saving} onClick={() => setSaving(!saving)}>Save As</button>
        </MoveNotes>
      )}

      {needs && needs.length > 0 && <BuyStrip lines={needs} units={units} onOpen={() => setTab("buy")} />}

      <div className="recipe-layout">
        {wide && ingredients}
        <div className="recipe-panel" ref={panel}>
          <div className="tab-bar all-tabs" role="tablist" aria-label="Recipe sections">
            {tabs.map(([key, label]) => (
              <button key={key} type="button" role="tab" aria-selected={shown === key} className={shown === key ? "active" : ""} onClick={() => setTab(key)}>{label}</button>
            ))}
          </div>

          {shown === "recipe" && ingredients}

          {shown === "buy" && <ToBuyTab lines={needs} units={units} versionId={id} />}

          {processProps && shown === "mash" && <MashTab {...processProps} />}
          {processProps && shown === "ferment" && <FermentTab {...processProps} />}
          {processProps && shown === "water" && <WaterTab {...processProps} />}
          {processProps && shown === "yeast" && <YeastTab {...processProps} />}

          {shown === "checks" && (
            <section className="card compact-card" aria-label="Recipe checks">
              <h3 className="process-heading">Style checks <InfoTip topic="checks" label="checks" /></h3>
              {checks.style && <p className="muted style-source">{checks.style.guide} {checks.style.code} {checks.style.name}{checks.style.source === "built-in" ? " · built-in BJCP ranges" : " · your imported style"}</p>}
              <ul className="check-list">
                {sortFindings(checks.findings).map((finding) => (
                  <li key={finding.check} className={`check-row ${finding.status}`}>
                    <span className="check-status">{statusLabel(finding.status)}</span>
                    <span>{finding.message}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {shown === "ai" && <AiReview versionId={id} ownStyle={design.style_name ?? null} ownChecks={checks} gravityUnit={gravityUnit} />}

          {shown === "history" && <HistoryTab recipeId={design.recipe_id} versionId={id} gravityUnit={gravityUnit} />}

          {shown === "target" && <TasteTarget versionId={id} />}

          {shown === "batches" && (
            <section className="card compact-card" aria-label="Batches">
              <h3 className="process-heading">Batches <InfoTip topic="batches" label="batches" /></h3>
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
                <label>Into fermenter ({units === "metric" ? "L" : "gal"})<input name="volume_gal" type="number" min="0.1" step="0.1" /></label>
                <label className="full">Notes<input name="notes" maxLength={4000} /></label>
                {batchError && <p className="field-error full" role="alert">{batchError}</p>}
                <button className="primary" disabled={busy}>Log batch</button>
              </form>
            </section>
          )}
        </div>
      </div>

      <LearnCard path={`recipe-versions/${id}`} title="Learn for this recipe" />
    </div>
  );
}
