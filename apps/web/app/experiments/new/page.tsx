"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { ApiError, apiFetch } from "@/lib/api";
import type { Ingredient } from "@/lib/designer";
import { CHANGE_KINDS, EMPTY_CHANGE, LINE_KINDS, canSplit, changePayload, lineLabel, stepsFor, type ChangeDraft, type ChangeKind, type ExperimentDetail } from "@/lib/experiments";
import type { Batch } from "@/lib/lab";
import { formatTemp, tempLabel } from "@/lib/process";
import type { RecipeDesign } from "@/lib/recipe";
import { displayUnit, versionLabel, type VersionSummary } from "@/lib/recipeEdit";
import { clientStorage, loadTempUnit, loadUnits } from "@/lib/settings";

type Listed = { name: string; version_id: string; version_number: number };
type Odds = { tasters: number; needed: number | null; chance_percent: number };

/** Plan an experiment: pick a recipe, change one thing, choose how to brew the two beers. */
export default function NewExperiment() {
  const router = useRouter();
  const [recipes, setRecipes] = useState<Listed[]>([]);
  const [versionId, setVersionId] = useState("");
  const [design, setDesign] = useState<RecipeDesign>();
  const [catalog, setCatalog] = useState<Ingredient[]>([]);
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [odds, setOdds] = useState<Odds[]>([]);
  const [draft, setDraft] = useState<ChangeDraft>(EMPTY_CHANGE);
  const [split, setSplit] = useState(true);
  const [control, setControl] = useState("");
  const [tasters, setTasters] = useState("12");
  const [expectation, setExpectation] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [units] = useState(() => loadUnits(clientStorage()));
  const [temps] = useState(() => loadTempUnit(clientStorage()));

  useEffect(() => {
    // ?version=<id> comes from the recipe page; &against=<id> plans another round.
    const query = new URLSearchParams(window.location.search);
    const against = query.get("against");
    Promise.all([apiFetch<Listed[]>("/recipes"), apiFetch<Ingredient[]>("/ingredients"), apiFetch<Odds[]>("/lab/triangle-odds")])
      .then(([listed, items, table]) => {
        setRecipes([...listed].sort((a, b) => a.name.localeCompare(b.name)));
        setCatalog(items);
        setOdds(table);
        setVersionId(query.get("version") ?? "");
        if (against) setDraft({ ...EMPTY_CHANGE, kind: "version", version: against });
        if (query.get("design") === "separate") setSplit(false);
      })
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError((reason as Error).message);
      });
  }, [router]);

  useEffect(() => {
    if (!versionId) return;
    let current = true;
    Promise.all([apiFetch<RecipeDesign>(`/recipe-designs/${versionId}`), apiFetch<Batch[]>(`/lab/batches?recipe_version_id=${versionId}`)])
      .then(async ([loaded, brewed]) => {
        const all = await apiFetch<VersionSummary[]>(`/recipes/${loaded.recipe_id}/versions`);
        if (!current) return;
        setDesign(loaded);
        setBatches(brewed);
        setVersions(all);
      })
      .catch((cause: Error) => { if (current) setError(cause.message); });
    return () => { current = false; };
  }, [versionId]);

  const byId = useMemo(() => new Map(catalog.map((item) => [item.id, item])), [catalog]);
  const categories = useMemo(() => new Map(catalog.map((item) => [item.id, item.category as string])), [catalog]);

  function patch(change: Partial<ChangeDraft>) {
    setDraft((current) => ({ ...current, ...change }));
    setError("");
  }
  function pickRecipe(id: string) {
    setDesign(undefined);
    setVersionId(id);
    setControl("");
    setDraft(EMPTY_CHANGE);
    setError("");
  }

  const loaded = design && design.version_id === versionId ? design : undefined;
  const lines = loaded?.ingredients ?? [];
  const line = draft.line === "" ? undefined : lines[Number(draft.line)];
  const unit = line ? displayUnit(line.unit, categories.get(line.ingredient_id) ?? "", units) : "";
  const steps = stepsFor(draft.kind, loaded?.process);
  const timed = (item: (typeof lines)[number]) => ["BOIL", "FIRST_WORT", "WHIRLPOOL"].includes(item.use_stage);
  const splitPossible = canSplit(draft.kind, line);
  const useSplit = split && splitPossible && !control;
  const swaps = line
    ? catalog.filter((item) => item.category === categories.get(line.ingredient_id) && item.canonical_unit === line.unit && item.id !== line.ingredient_id).sort((a, b) => a.name.localeCompare(b.name))
    : [];
  const chance = odds.find((row) => row.tasters === Number(tasters));
  const others = versions.filter((version) => version.version_id !== versionId);

  async function save(event: FormEvent) {
    event.preventDefault();
    const { change, error: problem } = changePayload(draft, lines, categories, units, temps);
    if (!change) { setError(problem ?? "Say what you will change."); return; }
    setBusy(true);
    setError("");
    try {
      const made = await apiFetch<ExperimentDetail>("/lab/experiments", {
        method: "POST",
        body: JSON.stringify({
          control_version_id: versionId,
          change,
          design: useSplit ? "split" : "separate",
          expectation: expectation.trim() || null,
          planned_tasters: Number(tasters),
          control_batch_id: control || null,
        }),
      });
      router.push(`/experiments/${made.id}`);
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="page-shell compact-page exp-page">
      <div className="list-head">
        <h1>Plan an experiment <InfoTip topic="experiments" label="experiments" /></h1>
      </div>
      <form className="exp-form" onSubmit={save}>
        <section className="card" aria-labelledby="exp-recipe">
          <h2 id="exp-recipe">1. Recipe</h2>
          <label>Which recipe?
            <select value={versionId} onChange={(event) => pickRecipe(event.target.value)} required>
              <option value="" disabled>Pick a recipe</option>
              {versionId && !recipes.some((item) => item.version_id === versionId) && <option value={versionId}>{loaded ? `${loaded.name} v${loaded.version_number}` : "This recipe"}</option>}
              {recipes.map((item) => <option key={item.version_id} value={item.version_id}>{item.name} v{item.version_number}</option>)}
            </select>
          </label>
          {versionId && !loaded && !error && <p className="muted">Loading the recipe…</p>}
        </section>

        {loaded && <>
          <section className="card" aria-labelledby="exp-change">
            <h2 id="exp-change">2. The one change <InfoTip topic="experimentChange" label="the change" /></h2>
            <div className="exp-fields">
              <label>What will you change?
                <select value={draft.kind} onChange={(event) => setDraft({ ...EMPTY_CHANGE, kind: event.target.value as ChangeKind })}>
                  {CHANGE_KINDS.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
                </select>
              </label>
              {LINE_KINDS.includes(draft.kind) && (
                <label>Ingredient
                  <select value={draft.line} onChange={(event) => patch({ line: event.target.value, swap: "", amount: "", minutes: "" })}>
                    <option value="" disabled>Pick an ingredient</option>
                    {lines.map((item, index) => (draft.kind === "ingredient_time" && !timed(item) ? null : (
                      <option key={index} value={index}>{lineLabel(item, byId.get(item.ingredient_id)?.name ?? "Ingredient", units)}</option>
                    )))}
                  </select>
                </label>
              )}
              {draft.kind === "ingredient_amount" && line && (
                <label>New amount ({unit})<input inputMode="decimal" value={draft.amount} onChange={(event) => patch({ amount: event.target.value })} /></label>
              )}
              {draft.kind === "ingredient_time" && line && (
                <label>New time (minutes)<input inputMode="numeric" value={draft.minutes} onChange={(event) => patch({ minutes: event.target.value })} /></label>
              )}
              {draft.kind === "swap_ingredient" && line && (
                <label>Use instead
                  <select value={draft.swap} onChange={(event) => patch({ swap: event.target.value })}>
                    <option value="" disabled>Pick a replacement</option>
                    {swaps.map((item) => <option key={item.id} value={item.id}>{item.name}{item.manufacturer ? ` (${item.manufacturer})` : ""}</option>)}
                  </select>
                </label>
              )}
              {(draft.kind === "mash_temperature" || draft.kind === "fermentation_temperature") && (steps.length === 0 ? (
                <p className="muted">This recipe has no {draft.kind === "mash_temperature" ? "mash" : "fermentation"} steps yet. <Link href={`/recipes/${versionId}/edit`}>Add them to the recipe</Link> first.</p>
              ) : <>
                <label>Step
                  <select value={draft.step} onChange={(event) => patch({ step: event.target.value })}>
                    {steps.map((step, index) => <option key={index} value={index + 1}>{step.name}, now {formatTemp(step.temperature_c, temps)}</option>)}
                  </select>
                </label>
                <label>New temperature ({tempLabel(temps)})<input inputMode="decimal" value={draft.temperature} onChange={(event) => patch({ temperature: event.target.value })} /></label>
              </>)}
              {draft.kind === "mash_ph" && (
                <label>New mash pH{loaded.process?.mash.ph ? ` (now ${Number(loaded.process.mash.ph).toFixed(2)})` : ""}<input inputMode="decimal" value={draft.ph} onChange={(event) => patch({ ph: event.target.value })} placeholder="5.30" /></label>
              )}
              {draft.kind === "process" && (
                <label className="wide">What will you do differently?<input value={draft.text} maxLength={200} onChange={(event) => patch({ text: event.target.value })} placeholder="e.g. Closed transfer instead of open racking" /></label>
              )}
              {draft.kind === "version" && (others.length === 0 ? (
                <p className="muted">This recipe has only one version.</p>
              ) : (
                <label className="wide">Compare with
                  <select value={draft.version} onChange={(event) => patch({ version: event.target.value })}>
                    <option value="" disabled>Pick a version</option>
                    {others.map((version) => <option key={version.version_id} value={version.version_id}>{versionLabel(version)}</option>)}
                  </select>
                </label>
              ))}
            </div>
            <label>What do you expect to happen?<input value={expectation} maxLength={2000} onChange={(event) => setExpectation(event.target.value)} placeholder="Optional, e.g. More citrus aroma, same bitterness" /></label>
          </section>

          <section className="card" aria-labelledby="exp-design">
            <h2 id="exp-design">3. How to brew it <InfoTip topic="experimentDesign" label="how to brew it" /></h2>
            <div className="exp-choices" role="radiogroup" aria-label="How to brew it">
              <button type="button" role="radio" aria-checked={useSplit} disabled={!splitPossible} className={useSplit ? "exp-choice selected" : "exp-choice"} onClick={() => { setSplit(true); setControl(""); }}>
                <strong>One brew day, two fermenters</strong>
                <span>{splitPossible ? "Fairest: both beers start from the same wort. Each fermenter gets half the batch." : LINE_KINDS.includes(draft.kind) && !line ? "For changes made after the boil: yeast, dry hops, fermentation temperature." : "Not possible here, because this change is made before the wort reaches the fermenter."}</span>
              </button>
              <button type="button" role="radio" aria-checked={!useSplit} className={useSplit ? "exp-choice" : "exp-choice selected"} onClick={() => setSplit(false)}>
                <strong>Two brew days</strong>
                <span>Brew the full recipe twice, as close together as you can. Works for any change.</span>
              </button>
            </div>
            {!useSplit && batches.length > 0 && (
              <label>The original beer
                <select value={control} onChange={(event) => setControl(event.target.value)}>
                  <option value="">Brew it again</option>
                  {batches.map((batch) => <option key={batch.id} value={batch.id}>Use {batch.label}{batch.packaged_on ? `, packaged ${batch.packaged_on}` : ""}</option>)}
                </select>
              </label>
            )}
          </section>

          <section className="card" aria-labelledby="exp-tasters">
            <h2 id="exp-tasters">4. Blind tasting <InfoTip topic="experimentTasters" label="tasters" /></h2>
            <label className="exp-tasters">Tasters you can get<input type="number" min={3} max={60} value={tasters} onChange={(event) => setTasters(event.target.value)} required /></label>
            {chance && <p className="muted">{chance.needed} of {chance.tasters} must find the odd cup. If half of people can taste the change, this test shows it about {chance.chance_percent}% of the time.{chance.chance_percent < 50 ? " Try for 9 or more tasters, or it may not settle anything." : ""}</p>}
          </section>

          {error && <p className="field-error" role="alert">{error}</p>}
          <div className="qa-start exp-save">
            <button className="tool-button primary-tool" disabled={busy}>{busy ? "Setting up…" : control ? "Set up the new batch" : "Set up both batches"}</button>
            <Link className="tool-button" href="/experiments">Cancel</Link>
          </div>
        </>}
        {!loaded && error && <p className="field-error" role="alert">{error}</p>}
      </form>
    </div>
  );
}
