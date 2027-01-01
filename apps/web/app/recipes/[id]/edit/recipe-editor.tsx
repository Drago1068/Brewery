"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { apiFetch } from "@/lib/api";
import { USE_STAGES, type Ingredient } from "@/lib/designer";
import { applyDraft, type BatchDiagnosis, type DraftChange } from "@/lib/diagnosis";
import { ideaFromSearch, ideaNotes, ideaProcess, type IdeaSource, type NewIdea } from "@/lib/ideas";
import { presetMash, tempInput, tempToC, MASH_PRESETS } from "@/lib/process";
import { type RecipeDesign } from "@/lib/recipe";
import { SALT_LIBRARY_NAME, findSalt, previewLines, yeastAttenuation, type Preview } from "@/lib/recipeDesign";
import { amountChanges, applyAmounts, changeNotes, mainRest, stepsFromSearch, type AdjustResult, type Move, type Step } from "@/lib/recipeAdjust";
import { lineChanges, newEditLine, toDisplay, toEditLines, toPayloadLines, volumeToLiters, type EditLine } from "@/lib/recipeEdit";
import type { StyleName } from "@/lib/aiReview";
import { clientStorage, loadUnits } from "@/lib/settings";

import { IngredientPicker } from "./ingredient-picker";
import { LiveStats } from "./live-stats";
import { SaveAs, type SaveChoice } from "@/app/recipes/[id]/save-as";
import { MoveNotes } from "@/app/recipes/[id]/move-notes";
import { StyleOptions } from "@/app/recipes/[id]/style-slider";
import { InfoTip } from "@/app/components/info-tip";
import { LearnCard } from "@/app/components/learn-card";

import { ProcessEditor, draftPayload, toDraft, type ProcessDraft, type SaltPlan } from "./process-editor";

type Equipment = { id: string; name: string; is_default: boolean; default_batch_liters: string };
type Design = RecipeDesign & { style_name: string | null; boil_duration_minutes: number | null; notes: string | null };

const STAGE_LABEL: Record<string, string> = {
  MASH: "Mash", FIRST_WORT: "First wort", BOIL: "Boil", WHIRLPOOL: "Whirlpool", DRY_HOP: "Dry hop",
  FERMENTATION: "Ferment", PACKAGING: "Package", MISCELLANEOUS: "Other",
};
const CATEGORY_ORDER = ["FERMENTABLE", "HOP", "YEAST"];
const PROCESS_KEYS = ["mash", "mashPh", "fermentation", "carbonation", "starter", "water"];

/** Everything a save stores, to tell what differs from the version that was opened. */
type Start = { lines: EditLine[]; style: string; equipmentId: string; batch: string; boil: string; attenuation: string; draft?: ProcessDraft };

/** A blank recipe: default equipment's batch, 60 min boil, single infusion at 152°F. */
function blankProcess() {
  return {
    mash: { ph: "5.40", steps: presetMash(MASH_PRESETS[0]) },
    fermentation: null, carbonation: null, yeast_starter: null, water: null, target_carbonation_volumes: null,
  };
}

/** The recipe editor (BeerSmith style, live numbers). With `versionId` it saves the next
 * version of that recipe (Brewfather style, the old version is never changed); without it
 * it creates a new recipe, blank or from an AI recipe idea (?ideas=<id>&idea=<n>). */
export function RecipeEditor({ versionId }: { versionId?: string }) {
  const router = useRouter();
  const creating = !versionId;
  const [design, setDesign] = useState<Design>();
  const [catalog, setCatalog] = useState<Ingredient[]>([]);
  const [lines, setLines] = useState<EditLine[]>([]);
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [units] = useState(() => loadUnits(clientStorage()));
  const volumeUnit = units === "metric" ? "L" : "gal";
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [equipmentId, setEquipmentId] = useState("");
  const [styles, setStyles] = useState<StyleName[]>([]);
  const [style, setStyle] = useState("");
  const [batch, setBatch] = useState("");
  const [boil, setBoil] = useState("60");
  const [attenuation, setAttenuation] = useState("75");
  const [attenuationTouched, setAttenuationTouched] = useState(false);
  const [draft, setDraft] = useState<ProcessDraft>();
  const [dirty, setDirty] = useState<Set<string>>(new Set());
  const [diagnosis, setDiagnosis] = useState<BatchDiagnosis>();
  const [idea, setIdea] = useState<{ source: IdeaSource; idea: NewIdea }>();
  const [aiKeys, setAiKeys] = useState<Set<string>>(new Set());
  const [byHand, setByHand] = useState<DraftChange[]>([]);
  const [preview, setPreview] = useState<Preview>();
  const [previewKeys, setPreviewKeys] = useState<string[]>([]);
  const [calculating, setCalculating] = useState(false);
  const previewRun = useRef(0);
  const [moves, setMoves] = useState<Move[]>([]);
  const [adjusting, setAdjusting] = useState(false);
  const [adjustError, setAdjustError] = useState("");
  const replayed = useRef(false);
  const [opened, setOpened] = useState<Start>();
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");

  function changeProcess(key: string, next: Partial<ProcessDraft>) {
    setDraft((current) => (current ? { ...current, ...next } : current));
    setDirty((current) => new Set(current).add(key));
  }

  useEffect(() => {
    // ?diagnosis=<id>: open an AI batch diagnosis draft on top of this version.
    // ?style=<name>: start with another style, from a "what if" AI review.
    const diagnosisId = versionId ? new URLSearchParams(window.location.search).get("diagnosis") : null;
    const askedStyle = versionId ? new URLSearchParams(window.location.search).get("style") : null;
    const ideaSource = versionId ? null : ideaFromSearch(window.location.search);
    Promise.all([
      versionId ? apiFetch<Design>(`/recipe-designs/${versionId}`) : Promise.resolve(undefined),
      apiFetch<Ingredient[]>("/ingredients"), apiFetch<Equipment[]>("/equipment-profiles"), apiFetch<StyleName[]>("/styles").catch(() => []),
      diagnosisId ? apiFetch<BatchDiagnosis>(`/lab/diagnoses/${diagnosisId}`) : Promise.resolve(undefined),
      ideaSource ? apiFetch<NewIdea>(`/recipe-ideas/${ideaSource.ideas_id}/new/${ideaSource.idea_number}`) : Promise.resolve(undefined),
    ])
      .then(([loaded, items, profiles, styleNames, diagnosed, suggested]) => {
        setEquipment(profiles);
        setStyles(styleNames);
        const fallback = profiles.find((p) => p.is_default) ?? profiles[0];
        const fromIdea: Design | undefined = suggested && {
          recipe_id: "", version_id: "", version_number: 0, name: suggested.name, batch_size_liters: suggested.batch_size_liters,
          calculations: { apparent_attenuation_assumption: suggested.attenuation }, ingredients: suggested.lines,
          equipment_profile_id: suggested.equipment_profile_id, style_name: suggested.style_name, boil_duration_minutes: suggested.boil_minutes, notes: null,
        };
        if (suggested && ideaSource) setIdea({ source: ideaSource, idea: suggested });
        const start: Design = loaded ?? fromIdea ?? {
          recipe_id: "", version_id: "", version_number: 0, name: "", batch_size_liters: fallback?.default_batch_liters ?? "",
          calculations: {}, ingredients: [], equipment_profile_id: fallback?.id ?? null, style_name: null, boil_duration_minutes: 60, notes: null,
        };
        // A recipe without equipment starts on the default profile (BeerSmith pattern).
        setEquipmentId(start.equipment_profile_id ?? fallback?.id ?? "");
        setStyle(askedStyle || (start.style_name ?? ""));
        const startBatch = start.batch_size_liters ? toDisplay(start.batch_size_liters, units === "metric" ? "L" : "gal") : "";
        const startBoil = start.boil_duration_minutes === null ? "" : String(start.boil_duration_minutes);
        setBatch(startBatch);
        setBoil(startBoil);
        const savedAttenuation = Number(start.calculations.apparent_attenuation_assumption);
        const startAttenuation = Number.isFinite(savedAttenuation) && savedAttenuation > 0 ? String(Number((savedAttenuation * 100).toFixed(1))) : "75";
        setAttenuation(startAttenuation);
        const rank = (ingredientId: string) => {
          const index = CATEGORY_ORDER.indexOf(items.find((item) => item.id === ingredientId)?.category ?? "");
          return index === -1 ? CATEGORY_ORDER.length : index;
        };
        let startLines = toEditLines([...start.ingredients].sort((a, b) => rank(a.ingredient_id) - rank(b.ingredient_id)), items, units);
        let startDraft = loaded ? (loaded.process ? toDraft(loaded.process, units) : undefined) : toDraft(suggested ? ideaProcess(suggested) : blankProcess(), units);
        if (!loaded) setDirty(new Set(PROCESS_KEYS));
        setName(start.name);
        setOpened({ lines: startLines, style: start.style_name ?? "", equipmentId: start.equipment_profile_id ?? fallback?.id ?? "", batch: startBatch, boil: startBoil, attenuation: startAttenuation, draft: startDraft });
        if (loaded && diagnosed && diagnosed.recipe_version_id === loaded.version_id) {
          const applied = applyDraft(startLines, startDraft, diagnosed.draft, units);
          startLines = applied.lines;
          startDraft = applied.process;
          setDirty(new Set(applied.dirty));
          setAiKeys(new Set(applied.changedKeys));
          setByHand(applied.byHand);
          setDiagnosis(diagnosed);
        }
        setDraft(startDraft);
        setCatalog(items);
        setLines(startLines);
        setDesign(start);
      })
      .catch((cause: Error) => setError(cause.message));
  }, [versionId, units]);

  // Live numbers: ask the server (same code as a save) shortly after each change.
  useEffect(() => {
    if (!design || !equipmentId) return;
    const liters = volumeToLiters(batch, units);
    const { ingredients, keys } = previewLines(lines);
    if (!liters) return;
    const run = ++previewRun.current;
    const timer = window.setTimeout(() => {
      setCalculating(true);
      const att = Number(attenuation);
      apiFetch<Preview>("/recipe-calculations/preview", {
        method: "POST",
        body: JSON.stringify({
          equipment_profile_id: equipmentId,
          batch_size_liters: liters,
          boil_duration_minutes: Number(boil) || 0,
          apparent_attenuation: Number.isFinite(att) && att >= 30 && att <= 100 ? (att / 100).toFixed(3) : null,
          style_name: style.trim() || null,
          source_version_id: design.version_id || null,
          ingredients,
        }),
      })
        .then((result) => { if (run === previewRun.current) { setPreview(result); setPreviewKeys(keys); } })
        .catch(() => undefined)
        .finally(() => { if (run === previewRun.current) setCalculating(false); });
    }, 350);
    return () => window.clearTimeout(timer);
  }, [design, lines, equipmentId, batch, boil, attenuation, style, units]);

  /** Sliders moved: the server works out the amounts, the rows show them. */
  async function adjust(...steps: Step[]) {
    const liters = volumeToLiters(batch, units);
    const { ingredients, keys } = previewLines(lines);
    const att = Number(attenuation);
    if (!liters || !equipmentId) { setAdjustError("Set the equipment and batch size first."); return; }
    const rest = draft ? mainRest(draft.mash, units === "metric") : -1;
    setAdjusting(true);
    setAdjustError("");
    try {
      const result = await apiFetch<AdjustResult>("/recipe-calculations/adjust", {
        method: "POST",
        body: JSON.stringify({
          equipment_profile_id: equipmentId,
          batch_size_liters: liters,
          boil_duration_minutes: Number(boil) || 0,
          apparent_attenuation: Number.isFinite(att) && att >= 30 && att <= 100 ? (att / 100).toFixed(3) : null,
          source_version_id: design?.version_id || null,
          ingredients,
          mash_temperature_c: draft && rest >= 0 ? tempToC(draft.mash[rest].temp, units) : null,
          steps,
        }),
      });
      const applied = applyAmounts(lines, keys, result.amounts);
      const move: Move = { notes: changeNotes(result.changes, "sg"), amounts: applied.before, attenuation };
      setLines(applied.lines);
      setPreview((current) => (current ? { ...current, outputs: result.outputs } : current));
      if (draft && rest >= 0 && result.changes.some((change) => change.metric === "fg")) {
        move.mash = { index: rest, temp: draft.mash[rest].temp };
        setAttenuation(String(Number((Number(result.apparent_attenuation) * 100).toFixed(1))));
        setAttenuationTouched(true);
        changeProcess("mash", { mash: draft.mash.map((step, index) => (index === rest ? { ...step, temp: tempInput(result.mash_temperature_c, units) } : step)) });
      }
      setMoves((current) => [...current, move]);
    } catch (cause) {
      setAdjustError((cause as Error).message);
    } finally {
      setAdjusting(false);
    }
  }

  function undoAdjust() {
    const last = moves[moves.length - 1];
    if (!last) return;
    setAdjustError("");
    setLines((current) => current.map((line) => (line.key in last.amounts ? { ...line, amount: last.amounts[line.key] } : line)));
    if (last.mash && draft) {
      const { index, temp } = last.mash;
      setAttenuation(last.attenuation);
      changeProcess("mash", { mash: draft.mash.map((step, at) => (at === index ? { ...step, temp } : step)) });
    }
    setMoves(moves.slice(0, -1));
  }

  // Slider moves made on the recipe page come along to the editor.
  useEffect(() => {
    if (!design || replayed.current) return;
    replayed.current = true;
    const steps = versionId ? stepsFromSearch(window.location.search) : [];
    if (steps.length) window.setTimeout(() => void adjust(...steps));
  });

  function patch(key: string, change: Partial<EditLine>) {
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...change } : line)));
  }

  function addLine(item: Ingredient) {
    setCatalog((current) => (current.some((entry) => entry.id === item.id) ? current : [...current, item]));
    setLines((current) => [...current, newEditLine(item, `new-${Date.now()}-${current.length}`, units)]);
    const att = yeastAttenuation(item);
    // BeerSmith takes the yeast's average attenuation unless the brewer set their own.
    if (att !== undefined && !attenuationTouched) setAttenuation(String(Number((att * 100).toFixed(1))));
  }

  /** Water tool: replace the recipe's salt lines with the amounts that hit the target. */
  async function applySalts(salts: SaltPlan) {
    setError("");
    try {
      let items = catalog;
      const picked: { item: Ingredient; grams: number }[] = [];
      for (const salt of salts) {
        let item = findSalt(items, salt.key);
        if (!item) {
          item = await apiFetch<Ingredient>("/ingredients", {
            method: "POST",
            body: JSON.stringify({ name: SALT_LIBRARY_NAME[salt.key], category: "WATER_ADDITION", canonical_unit: "g", attributes: {} }),
          });
          items = [...items, item];
        }
        picked.push({ item, grams: salt.grams });
      }
      const saltIds = new Set(["gypsum", "cacl2", "epsom", "nacl"].map((key) => findSalt(items, key)?.id).filter(Boolean));
      setCatalog(items);
      setLines((current) => [
        ...current.filter((line) => !saltIds.has(line.ingredient_id)),
        ...picked.map(({ item, grams }, index) => {
          const line = newEditLine(item, `salt-${Date.now()}-${index}`, units);
          return { ...line, use_stage: "MASH", amount: toDisplay(grams, line.display_unit) };
        }),
      ]);
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!creating) return; // an existing recipe is saved with Save As
    const created = await save({ name: name.trim(), separate: false, note: "" });
    if (created) router.push(`/recipes/${created}`);
  }

  /** The id of the saved version, or nothing when something has to be fixed first. */
  async function save(choice: SaveChoice): Promise<string | undefined> {
    if (!design) return;
    const payload = toPayloadLines(lines, catalog);
    if (payload.error) { setError(payload.error); return; }
    const body: Record<string, unknown> = {
      ...(choice.separate ? { new_recipe_name: choice.name } : { name: choice.name || undefined }),
      style_name: style.trim() || null,
      ingredients: payload.lines,
    };
    if (!creating) body.change_note = (choice.separate ? `From ${design.name} v${design.version_number}: ${choice.note}` : choice.note).slice(0, 500);
    if (diagnosis) body.diagnosis_id = diagnosis.id;
    if (idea) { Object.assign(body, idea.source); body.notes = ideaNotes(idea.idea); }
    const liters = volumeToLiters(batch, units);
    if (batch.trim() || creating) {
      if (!liters) { setError(`Batch size must be a number of ${volumeUnit} above 0.`); return; }
      body.batch_size_liters = liters;
    }
    if (boil.trim()) body.boil_duration_minutes = Number(boil);
    const att = Number(attenuation);
    if (!Number.isFinite(att) || att < 30 || att > 100) { setError("Attenuation must be 30 to 100 %."); return; }
    const savedAtt = Number(design.calculations.apparent_attenuation_assumption) * 100;
    if (creating || Math.abs(att - savedAtt) > 0.05) body.apparent_attenuation = (att / 100).toFixed(3);
    if (creating) {
      if (!equipmentId) { setError("Add an equipment profile first (Settings > Equipment)."); return; }
      body.equipment_profile_id = equipmentId;
    } else if (equipmentId && equipmentId !== design.equipment_profile_id) body.equipment_profile_id = equipmentId;
    if (draft) {
      const process = draftPayload(draft, dirty, units);
      if (process.error) { setError(process.error); return; }
      Object.assign(body, process.body);
    }
    setBusy(true);
    setError("");
    try {
      const created = creating
        ? await apiFetch<{ version_id: string }>("/recipe-designs", { method: "POST", body: JSON.stringify(body) })
        : await apiFetch<{ version_id: string }>(`/recipe-versions/${versionId}/new-version`, { method: "POST", body: JSON.stringify(body) });
      return created.version_id;
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  if (!design) return <div className="page-shell recipe-page">{error ? <div className="alert error" role="alert">{error}</div> : <p>Loading recipe…</p>}</div>;
  const byId = new Map(catalog.map((item) => [item.id, item]));
  const renamed = name.trim() && name.trim() !== design.name ? [`name ${name.trim()}`] : [];
  const settings = opened && [
    opened.style !== style && `style ${style || "none"}`,
    opened.equipmentId !== equipmentId && "equipment",
    opened.batch !== batch && `batch ${batch} ${volumeUnit}`,
    opened.boil !== boil && `boil ${boil} min`,
    opened.attenuation !== attenuation && `attenuation ${attenuation}%`,
    JSON.stringify(opened.draft) !== JSON.stringify(draft) && "mash, fermentation or water",
  ].filter((item): item is string => Boolean(item));
  const changes = opened ? [...lineChanges(opened.lines, lines, (id) => byId.get(id)?.name ?? "Ingredient", (stage) => STAGE_LABEL[stage] ?? stage), ...(settings ?? []), ...renamed] : [];
  const firstTemp = Number(draft?.fermentation?.steps[0]?.temp);
  const info = new Map(previewKeys.map((key, index) => [key, preview?.lines[index]]));

  return (
    <div className="page-shell recipe-page">
      <form className="edit-form" onSubmit={submit}>
        <div className="edit-head">
          <div className="eyebrow">
            {creating ? <><Link href="/">Recipe Design</Link> · new recipe</> : <><Link href={`/recipes/${versionId}`}>{design.name}</Link> · editing v{design.version_number}</>}
          </div>
          {diagnosis && (
            <div className="alert ai-draft" role="status">
              <strong>Draft from the AI diagnosis.</strong> {diagnosis.draft.length - byHand.length} change{diagnosis.draft.length - byHand.length === 1 ? "" : "s"} filled in (marked AI). Check them, then save; nothing is changed until you do.
              {byHand.length > 0 && <div>Still to do by hand: {byHand.map((c) => c.change).join("; ")}</div>}
            </div>
          )}
          {idea && (
            <div className="alert ai-draft" role="status">
              <strong>Draft from an AI recipe idea.</strong> {idea.idea.saved_version_id ? "You already saved this idea; saving again makes a second recipe." : "Check the amounts, then create the recipe; nothing is saved until you do."} Watch for: {idea.idea.watch_for}
              {idea.idea.checks.length > 0 && <div>Check: {idea.idea.checks.join("; ")}</div>}
            </div>
          )}
          <div className="edit-fields">
            <label className="wide">Name<input name="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={160} required placeholder="e.g. House Pale Ale" /></label>
            <label className="wide"><span>Style <InfoTip topic="style" label="style" /></span><select name="style_name" aria-label="Style" value={style} onChange={(e) => setStyle(e.target.value)}>
              <option value="">No style</option>
              <StyleOptions styles={styles} current={style} />
            </select></label>
            <label className="wide"><span>Equipment <InfoTip topic="equipment" label="equipment" /></span>
              <select aria-label="Equipment profile" value={equipmentId} onChange={(e) => setEquipmentId(e.target.value)}>
                {!equipmentId && <option value="">No equipment</option>}
                {equipment.map((item) => <option key={item.id} value={item.id}>{item.name}{item.is_default ? " (default)" : ""}</option>)}
              </select>
            </label>
            <label><span>Batch ({volumeUnit}) <InfoTip topic="batch" label="batch size" /></span><input name="batch_gal" inputMode="decimal" value={batch} onChange={(e) => setBatch(e.target.value)} /></label>
            <label><span>Boil (min) <InfoTip topic="boil" label="boil" /></span><input name="boil" inputMode="numeric" value={boil} onChange={(e) => setBoil(e.target.value)} /></label>
            <label><span>Attenuation % <InfoTip topic="attenuation" label="attenuation" /></span><input name="attenuation" inputMode="decimal" value={attenuation} onChange={(e) => { setAttenuation(e.target.value); setAttenuationTouched(true); }} /></label>
          </div>
        </div>

        <LiveStats preview={preview} units={units} busy={calculating} adjusting={adjusting} onMove={adjust} />
        {adjustError && <p className="field-error" role="alert">{adjustError}</p>}
        {moves.length > 0 && (
          <MoveNotes title="What the sliders changed" notes={moves[moves.length - 1].notes} changes={amountChanges(moves.map((move) => move.amounts), lines)} catalog={byId}>
            <button type="button" className="tool-button" disabled={adjusting} onClick={undoAdjust}>Undo</button>
          </MoveNotes>
        )}

        <section className="card compact-card">
          <div className="edit-table" role="table" aria-label="Ingredients">
            <div className="edit-row edit-header" role="row">
              <span>Ingredients <InfoTip topic="ingredients" label="ingredients" /></span><span>Amount</span><span>Use</span><span>Min</span><span>AA %</span><span>%/IBU <InfoTip topic="share" label="share" /></span><span />
            </div>
            {lines.map((line) => {
              const item = byId.get(line.ingredient_id);
              const name = item?.name ?? "Ingredient";
              const row = info.get(line.key);
              const figure = row?.percent ? `${row.percent}%` : row?.ibu ? `${row.ibu} IBU` : "";
              return (
                <div className={aiKeys.has(line.key) ? "edit-row ai-changed" : "edit-row"} role="row" key={line.key}>
                  <strong className="edit-name">{name}{aiKeys.has(line.key) && <span className="ai-tag">AI</span>}</strong>
                  <label className="edit-amount"><input aria-label={`${name} amount`} inputMode="decimal" value={line.amount} onChange={(e) => patch(line.key, { amount: e.target.value })} /><span>{line.display_unit}</span></label>
                  <select aria-label={`${name} use`} value={line.use_stage} onChange={(e) => patch(line.key, { use_stage: e.target.value })}>
                    {USE_STAGES.map((stage) => <option key={stage} value={stage}>{STAGE_LABEL[stage]}</option>)}
                  </select>
                  <input aria-label={`${name} minutes`} placeholder="min" inputMode="numeric" value={line.timing_minutes} onChange={(e) => patch(line.key, { timing_minutes: e.target.value })} />
                  {item?.category === "HOP"
                    ? <input aria-label={`${name} alpha acid`} placeholder={item.attributes?.alpha_acid_percent ? String(Number(item.attributes.alpha_acid_percent)) : "AA%"} inputMode="decimal" value={line.alpha} onChange={(e) => patch(line.key, { alpha: e.target.value })} />
                    : <span />}
                  <span className="edit-info" aria-label={`${name} share`}>{figure}</span>
                  <button type="button" className="row-remove" aria-label={`Remove ${name}`} onClick={() => setLines((current) => current.filter((entry) => entry.key !== line.key))}>×</button>
                </div>
              );
            })}
            {lines.length === 0 && <div className="edit-row edit-empty muted">No ingredients yet. Add grain, hops and yeast below.</div>}
          </div>
          {picking
            ? <IngredientPicker catalog={catalog} onPick={addLine} onCreated={addLine} />
            : null}
          <div className="edit-add">
            <button type="button" className="tool-button" aria-expanded={picking} onClick={() => setPicking(!picking)}>{picking ? "Done adding" : "+ Add ingredient"}</button>
          </div>
        </section>

        {draft && (
          <ProcessEditor
            draft={draft}
            units={units}
            change={changeProcess}
            context={{
              totalLiters: Number(preview?.outputs?.total_liquor_liters) || undefined,
              mashLiters: Number(preview?.outputs?.strike_liters) || undefined,
              batchLiters: Number(volumeToLiters(batch, units)) || undefined,
              og: Number(preview?.outputs?.og) || undefined,
              onApplySalts: applySalts,
            }}
          />
        )}

        <LearnCard
          path="draft"
          title="Learn for this recipe"
          newTab
          draft={{
            ingredients: previewLines(lines).ingredients,
            style_name: style.trim() || null,
            og: Number(preview?.outputs?.og) || undefined,
            abv: Number(preview?.outputs?.abv_percent_estimate) || undefined,
            srm: Number(preview?.outputs?.color_srm_estimate) || undefined,
            ibu: Number(preview?.outputs?.ibu_estimate) || undefined,
            ferment_c: firstTemp && Number.isFinite(firstTemp) ? (units === "metric" ? firstTemp : (firstTemp - 32) / 1.8) : undefined,
            water_target: Object.values(draft?.water?.target ?? {}).some(Boolean),
          }}
        />

        {creating && (
          <div className="edit-save">
            {error && <p className="field-error" role="alert">{error}</p>}
            <div className="edit-buttons">
              <button className="primary" disabled={busy}>{busy ? "Saving…" : "Create recipe"}</button>
              <Link className="tool-button" href={idea ? "/recipes/from-stock" : "/"}>Cancel</Link>
            </div>
          </div>
        )}
      </form>
      {!creating && (
        <section className={changes.length ? "card compact-card save-bar changed" : "card compact-card save-bar"} aria-label="Save">
          <div className="adjust-head">
            <strong>{changes.length ? "Changed, not saved yet" : "No changes yet"}</strong>
            <div className="adjust-actions">
              <Link className="tool-button" href={`/recipes/${versionId}`}>Cancel</Link>
              {changes.length > 0 && <button type="button" className="tool-button primary-tool" aria-expanded={saving} onClick={() => setSaving(!saving)}>Save As</button>}
            </div>
          </div>
          {changes.length > 0 && <p className="small muted">{changes.slice(0, 3).join(", ")}{changes.length > 3 && ` and ${changes.length - 3} more`}</p>}
          {error && <p className="field-error" role="alert">{error}</p>}
          {saving && changes.length > 0 && <SaveAs key={name} name={design.name} startName={name.trim() || design.name} startRename={renamed.length === changes.length} style={opened?.style === style ? "" : style} busy={busy} summary={changes.join(", ").slice(0, 400)} startNote={diagnosis?.diagnosis.change_note.slice(0, 500)} onSave={save} />}
        </section>
      )}
    </div>
  );
}
