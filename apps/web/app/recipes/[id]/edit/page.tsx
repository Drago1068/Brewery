"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { apiFetch } from "@/lib/api";
import { USE_STAGES, type Ingredient } from "@/lib/designer";
import { type RecipeDesign } from "@/lib/recipe";
import { clientStorage, loadUnits } from "@/lib/settings";
import { applyDraft, type BatchDiagnosis, type DraftChange } from "@/lib/diagnosis";
import { newEditLine, toDisplay, toEditLines, toPayloadLines, volumeToLiters, type EditLine } from "@/lib/recipeEdit";

import { ProcessEditor, draftPayload, toDraft, type ProcessDraft } from "./process-editor";

type Equipment = { id: string; name: string; is_default: boolean; default_batch_liters: string };
type StyleName = { name: string; code: string; category: string };

type Design = RecipeDesign & { style_name: string | null; boil_duration_minutes: number | null; notes: string | null };

const STAGE_LABEL: Record<string, string> = {
  MASH: "Mash", FIRST_WORT: "First wort", BOIL: "Boil", WHIRLPOOL: "Whirlpool", DRY_HOP: "Dry hop",
  FERMENTATION: "Ferment", PACKAGING: "Package", MISCELLANEOUS: "Other",
};
const CATEGORY_ORDER = ["FERMENTABLE", "HOP", "YEAST"];

/** Edit = save as a new version (Brewfather style). The version being edited is never changed. */
export default function EditRecipe() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [design, setDesign] = useState<Design>();
  const [catalog, setCatalog] = useState<Ingredient[]>([]);
  const [lines, setLines] = useState<EditLine[]>([]);
  const [adding, setAdding] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [units] = useState(() => loadUnits(clientStorage()));
  const volumeUnit = units === "metric" ? "L" : "gal";
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [equipmentId, setEquipmentId] = useState("");
  const [styles, setStyles] = useState<StyleName[]>([]);
  const [draft, setDraft] = useState<ProcessDraft>();
  const [dirty, setDirty] = useState<Set<string>>(new Set());
  const [diagnosis, setDiagnosis] = useState<BatchDiagnosis>();
  const [aiKeys, setAiKeys] = useState<Set<string>>(new Set());
  const [byHand, setByHand] = useState<DraftChange[]>([]);

  function changeProcess(key: string, next: Partial<ProcessDraft>) {
    setDraft((current) => (current ? { ...current, ...next } : current));
    setDirty((current) => new Set(current).add(key));
  }

  useEffect(() => {
    // ?diagnosis=<id>: open an AI batch diagnosis draft on top of this version.
    const diagnosisId = new URLSearchParams(window.location.search).get("diagnosis");
    Promise.all([
      apiFetch<Design>(`/recipe-designs/${id}`), apiFetch<Ingredient[]>("/ingredients"), apiFetch<Equipment[]>("/equipment-profiles"), apiFetch<StyleName[]>("/styles").catch(() => []),
      diagnosisId ? apiFetch<BatchDiagnosis>(`/lab/diagnoses/${diagnosisId}`) : Promise.resolve(undefined),
    ])
      .then(([loaded, items, profiles, styleNames, diagnosed]) => {
        setEquipment(profiles);
        setStyles(styleNames);
        // A recipe without equipment starts on the default profile (BeerSmith pattern).
        setEquipmentId(loaded.equipment_profile_id ?? profiles.find((p) => p.is_default)?.id ?? "");
        const rank = (ingredientId: string) => {
          const index = CATEGORY_ORDER.indexOf(items.find((item) => item.id === ingredientId)?.category ?? "");
          return index === -1 ? CATEGORY_ORDER.length : index;
        };
        let startLines = toEditLines([...loaded.ingredients].sort((a, b) => rank(a.ingredient_id) - rank(b.ingredient_id)), items, units);
        let startDraft = loaded.process ? toDraft(loaded.process, units) : undefined;
        if (diagnosed && diagnosed.recipe_version_id === loaded.version_id) {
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
        setDesign(loaded);
      })
      .catch((cause: Error) => setError(cause.message));
  }, [id, units]);

  function patch(key: string, change: Partial<EditLine>) {
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...change } : line)));
  }

  function addLine() {
    const item = catalog.find((entry) => entry.id === adding);
    if (!item) return;
    setLines((current) => [...current, newEditLine(item, `new-${Date.now()}`, units)]);
    setAdding("");
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!design) return;
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const payload = toPayloadLines(lines, catalog);
    if (payload.error) { setError(payload.error); return; }
    const body: Record<string, unknown> = {
      change_note: text("change_note"),
      name: text("name") || undefined,
      style_name: text("style_name") || null,
      ingredients: payload.lines,
    };
    if (diagnosis) body.diagnosis_id = diagnosis.id;
    if (text("batch_gal")) {
      const liters = volumeToLiters(text("batch_gal"), units);
      if (!liters) { setError(`Batch size must be a number of ${volumeUnit} above 0.`); return; }
      body.batch_size_liters = liters;
    }
    if (text("boil")) body.boil_duration_minutes = Number(text("boil"));
    if (equipmentId && equipmentId !== design.equipment_profile_id) body.equipment_profile_id = equipmentId;
    if (draft) {
      const process = draftPayload(draft, dirty, units);
      if (process.error) { setError(process.error); return; }
      Object.assign(body, process.body);
    }
    setBusy(true);
    setError("");
    try {
      const created = await apiFetch<{ version_id: string }>(`/recipe-versions/${id}/new-version`, { method: "POST", body: JSON.stringify(body) });
      router.push(`/recipes/${created.version_id}`);
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  if (!design) return <div className="page-shell recipe-page">{error ? <div className="alert error" role="alert">{error}</div> : <p>Loading recipe…</p>}</div>;
  const byId = new Map(catalog.map((item) => [item.id, item]));

  return (
    <div className="page-shell recipe-page">
      <form className="edit-form" onSubmit={save}>
        <div className="edit-head">
          <div className="eyebrow"><Link href={`/recipes/${id}`}>{design.name}</Link> · editing v{design.version_number}</div>
          {diagnosis && (
            <div className="alert ai-draft" role="status">
              <strong>Draft from the AI diagnosis.</strong> {diagnosis.draft.length - byHand.length} change{diagnosis.draft.length - byHand.length === 1 ? "" : "s"} filled in (marked AI). Check them, then save; nothing is changed until you do.
              {byHand.length > 0 && <div>Still to do by hand: {byHand.map((c) => c.change).join("; ")}</div>}
            </div>
          )}
          <div className="edit-fields">
            <label className="wide">Name<input name="name" defaultValue={design.name} maxLength={160} required /></label>
            <label className="wide">Style<input name="style_name" list="bjcp-styles" defaultValue={design.style_name ?? ""} maxLength={160} placeholder="Pick a BJCP style" /></label>
            <datalist id="bjcp-styles">{styles.map((style) => <option key={style.name} value={style.name}>{style.code} · {style.category}</option>)}</datalist>
            <label className="wide">Equipment
              <select aria-label="Equipment profile" value={equipmentId} onChange={(e) => setEquipmentId(e.target.value)}>
                {!equipmentId && <option value="">No equipment</option>}
                {equipment.map((item) => <option key={item.id} value={item.id}>{item.name}{item.is_default ? " (default)" : ""}</option>)}
              </select>
            </label>
            <label>Batch ({volumeUnit})<input name="batch_gal" inputMode="decimal" defaultValue={design.batch_size_liters ? toDisplay(design.batch_size_liters, units === "metric" ? "L" : "gal") : ""} /></label>
            <label>Boil (min)<input name="boil" inputMode="numeric" defaultValue={design.boil_duration_minutes ?? ""} /></label>
          </div>
        </div>

        <section className="card compact-card">
          <div className="edit-table" role="table" aria-label="Ingredients">
            <div className="edit-row edit-header" role="row">
              <span>Ingredient</span><span>Amount</span><span>Use</span><span>Min</span><span>AA %</span><span />
            </div>
            {lines.map((line) => {
              const item = byId.get(line.ingredient_id);
              const name = item?.name ?? "Ingredient";
              return (
                <div className={aiKeys.has(line.key) ? "edit-row ai-changed" : "edit-row"} role="row" key={line.key}>
                  <strong className="edit-name">{name}{aiKeys.has(line.key) && <span className="ai-tag">AI</span>}</strong>
                  <label className="edit-amount"><input aria-label={`${name} amount`} inputMode="decimal" value={line.amount} onChange={(e) => patch(line.key, { amount: e.target.value })} /><span>{line.display_unit}</span></label>
                  <select aria-label={`${name} use`} value={line.use_stage} onChange={(e) => patch(line.key, { use_stage: e.target.value })}>
                    {USE_STAGES.map((stage) => <option key={stage} value={stage}>{STAGE_LABEL[stage]}</option>)}
                  </select>
                  <input aria-label={`${name} minutes`} placeholder="min" inputMode="numeric" value={line.timing_minutes} onChange={(e) => patch(line.key, { timing_minutes: e.target.value })} />
                  {item?.category === "HOP"
                    ? <input aria-label={`${name} alpha acid`} placeholder="AA%" inputMode="decimal" value={line.alpha} onChange={(e) => patch(line.key, { alpha: e.target.value })} />
                    : <span />}
                  <button type="button" className="row-remove" aria-label={`Remove ${name}`} onClick={() => setLines((current) => current.filter((entry) => entry.key !== line.key))}>×</button>
                </div>
              );
            })}
          </div>
          <div className="edit-add">
            <select aria-label="Add ingredient" value={adding} onChange={(e) => setAdding(e.target.value)}>
              <option value="">Add ingredient…</option>
              {[...catalog].sort((a, b) => a.name.localeCompare(b.name)).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            <button type="button" className="tool-button" disabled={!adding} onClick={addLine}>Add</button>
          </div>
        </section>

        {draft && <ProcessEditor draft={draft} units={units} change={changeProcess} />}

        <div className="edit-save">
          <label>What changed (saved with v-next)<input name="change_note" required maxLength={500} defaultValue={diagnosis?.diagnosis.change_note.slice(0, 500) ?? ""} placeholder="e.g. +1 oz Citra whirlpool, mash 2°F lower" /></label>
          {error && <p className="field-error" role="alert">{error}</p>}
          <div className="edit-buttons">
            <button className="primary" disabled={busy}>{busy ? "Saving…" : "Save as new version"}</button>
            <Link className="tool-button" href={`/recipes/${id}`}>Cancel</Link>
          </div>
        </div>
      </form>
    </div>
  );
}
