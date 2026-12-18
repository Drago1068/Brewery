"use client";

import {
  CARBONATION_METHODS,
  DEFAULT_CARBONATION,
  DEFAULT_STARTER,
  FERMENTATION_PRESETS,
  IONS,
  MASH_PRESETS,
  PITCH_RATES,
  PRIMERS,
  WATER_PROFILES,
  presetFermentation,
  presetMash,
  tempInput,
  tempLabel,
  tempToC,
  type Carbonation,
  type Fermentation,
  type Ion,
  type MashStep,
  type Water,
  type YeastStarter,
} from "@/lib/process";
import type { UnitSystem } from "@/lib/settings";

/** What the edit form holds for the process tabs. Temperatures are kept as typed
 * (display units) and converted to °C on save. */
export type ProcessDraft = {
  mashPh: string;
  mash: { name: string; temp: string; minutes: string }[];
  fermentation: { profile: string; steps: { name: string; days: string; temp: string; end: string }[] } | null;
  carbonation: { method: Carbonation["method"]; volumes: string; temp: string; primer: string } | null;
  starter: YeastStarter | null;
  water: { profile_name: string; source_name: string; target: Record<Ion, string>; source: Record<Ion, string> } | null;
};

const blankIons = () => Object.fromEntries(IONS.map((i) => [i.key, ""])) as Record<Ion, string>;
const ionsText = (ions: Partial<Record<Ion, string | number | null>> | null | undefined) =>
  Object.fromEntries(IONS.map((i) => [i.key, ions?.[i.key] === null || ions?.[i.key] === undefined ? "" : String(Number(ions[i.key]))])) as Record<Ion, string>;

export function toDraft(
  process: { mash: { ph: string | null; steps: MashStep[] }; fermentation: Fermentation | null; carbonation: Carbonation | null; yeast_starter: YeastStarter | null; water: Water | null; target_carbonation_volumes: string | null },
  units: UnitSystem,
): ProcessDraft {
  return {
    mashPh: process.mash.ph ? String(Number(process.mash.ph)) : "",
    mash: process.mash.steps.map((s) => ({ name: s.name, temp: tempInput(s.temperature_c, units), minutes: s.minutes === null ? "" : String(s.minutes) })),
    fermentation: process.fermentation
      ? { profile: process.fermentation.profile ?? "", steps: process.fermentation.steps.map((s) => ({ name: s.name, days: String(Number(s.days)), temp: tempInput(s.temperature_c, units), end: tempInput(s.end_temperature_c ?? null, units) })) }
      : null,
    carbonation: process.carbonation
      ? { method: process.carbonation.method, volumes: String(Number(process.carbonation.volumes)), temp: tempInput(process.carbonation.temperature_c, units), primer: process.carbonation.primer ?? "" }
      : null,
    starter: process.yeast_starter ? { ...process.yeast_starter, package_date: process.yeast_starter.package_date ?? null } : null,
    water: process.water
      ? { profile_name: process.water.profile_name ?? "", source_name: process.water.source_name ?? "", target: ionsText(process.water.target), source: ionsText(process.water.source) }
      : null,
  };
}

const ionPayload = (ions: Record<Ion, string>) =>
  Object.fromEntries(IONS.map((i) => [i.key, ions[i.key].trim() === "" ? null : ions[i.key].trim()]));

/** The request fields for the sections the brewer changed, or an error message. */
export function draftPayload(draft: ProcessDraft, dirty: Set<string>, units: UnitSystem): { body: Record<string, unknown>; error?: string } {
  const body: Record<string, unknown> = {};
  if (dirty.has("mashPh")) body.target_mash_ph = draft.mashPh.trim() === "" ? null : draft.mashPh.trim();
  if (dirty.has("mash")) {
    const steps = [];
    for (const step of draft.mash) {
      const temperature_c = tempToC(step.temp, units);
      if (!step.name.trim() || temperature_c === null || step.minutes.trim() === "") return { body, error: "Each mash step needs a name, temperature and minutes." };
      steps.push({ name: step.name.trim(), temperature_c, minutes: Number(step.minutes) });
    }
    if (steps.length) body.mash_steps = steps;
  }
  if (dirty.has("fermentation")) {
    if (!draft.fermentation) body.fermentation = null;
    else {
      const steps = [];
      for (const step of draft.fermentation.steps) {
        const temperature_c = tempToC(step.temp, units);
        if (!step.name.trim() || temperature_c === null || step.days.trim() === "") return { body, error: "Each fermentation step needs a name, days and temperature." };
        steps.push({ name: step.name.trim(), days: step.days.trim(), temperature_c, end_temperature_c: tempToC(step.end, units) });
      }
      body.fermentation = { profile: draft.fermentation.profile.trim() || null, steps };
    }
  }
  if (dirty.has("carbonation")) {
    if (!draft.carbonation) body.carbonation = null;
    else {
      const temperature_c = tempToC(draft.carbonation.temp, units);
      if (temperature_c === null || draft.carbonation.volumes.trim() === "") return { body, error: "Carbonation needs volumes and a temperature." };
      body.carbonation = {
        method: draft.carbonation.method,
        volumes: draft.carbonation.volumes.trim(),
        temperature_c,
        primer: draft.carbonation.method === "keg" ? null : draft.carbonation.primer || "corn_sugar",
      };
    }
  }
  if (dirty.has("starter")) body.yeast_starter = draft.starter ? { ...draft.starter, package_date: draft.starter.package_date || null } : null;
  if (dirty.has("water")) {
    body.water = draft.water
      ? { profile_name: draft.water.profile_name.trim() || null, source_name: draft.water.source_name.trim() || null, target: ionPayload(draft.water.target), source: ionPayload(draft.water.source) }
      : null;
  }
  return { body };
}

type EditorProps = { draft: ProcessDraft; units: UnitSystem; change: (key: string, next: Partial<ProcessDraft>) => void };

export function ProcessEditor({ draft, units, change }: EditorProps) {
  const t = tempLabel(units);
  const setMash = (mash: ProcessDraft["mash"]) => change("mash", { mash });
  const setFerm = (fermentation: ProcessDraft["fermentation"]) => change("fermentation", { fermentation });
  const setCarb = (carbonation: ProcessDraft["carbonation"]) => change("carbonation", { carbonation });
  const setStarter = (starter: YeastStarter | null) => change("starter", { starter });
  const setWater = (water: ProcessDraft["water"]) => change("water", { water });
  const ferm = draft.fermentation;
  const carb = draft.carbonation;
  const starter = draft.starter;
  const water = draft.water;

  return (
    <div className="process-editor">
      <details className="card compact-card" open={draft.mash.length > 0 || undefined}>
        <summary>Mash</summary>
        <div className="process-fields">
          <label>Mash pH target<input inputMode="decimal" value={draft.mashPh} placeholder="5.3" onChange={(e) => change("mashPh", { mashPh: e.target.value })} /></label>
          <label>Start from
            <select value="" onChange={(e) => { const preset = MASH_PRESETS[Number(e.target.value)]; if (preset) setMash(presetMash(preset).map((s) => ({ name: s.name, temp: tempInput(s.temperature_c, units), minutes: String(s.minutes) }))); }}>
              <option value="">Mash profile…</option>
              {MASH_PRESETS.map((p, i) => <option key={p.name} value={i}>{p.name}</option>)}
            </select>
          </label>
        </div>
        <div className="step-rows">
          {draft.mash.map((step, index) => (
            <div className="step-row" key={index}>
              <input aria-label="Mash step name" value={step.name} onChange={(e) => setMash(draft.mash.map((s, i) => (i === index ? { ...s, name: e.target.value } : s)))} />
              <label className="unit-input"><input aria-label={`Mash step ${index + 1} temperature`} inputMode="decimal" value={step.temp} onChange={(e) => setMash(draft.mash.map((s, i) => (i === index ? { ...s, temp: e.target.value } : s)))} /><span>{t}</span></label>
              <label className="unit-input"><input aria-label={`Mash step ${index + 1} minutes`} inputMode="numeric" value={step.minutes} onChange={(e) => setMash(draft.mash.map((s, i) => (i === index ? { ...s, minutes: e.target.value } : s)))} /><span>min</span></label>
              <button type="button" className="row-remove" aria-label="Remove mash step" onClick={() => setMash(draft.mash.filter((_, i) => i !== index))}>×</button>
            </div>
          ))}
        </div>
        <button type="button" className="tool-button" onClick={() => setMash([...draft.mash, { name: draft.mash.length ? "Mash out" : "Saccharification", temp: units === "metric" ? (draft.mash.length ? "76" : "67") : (draft.mash.length ? "168" : "152"), minutes: draft.mash.length ? "10" : "60" }])}>Add mash step</button>
      </details>

      <details className="card compact-card" open={ferm ? true : undefined}>
        <summary>Fermentation</summary>
        <div className="process-fields">
          <label>Start from
            <select value="" onChange={(e) => { const preset = FERMENTATION_PRESETS[Number(e.target.value)]; if (preset) { const f = presetFermentation(preset); setFerm({ profile: f.profile ?? "", steps: f.steps.map((s) => ({ name: s.name, days: s.days, temp: tempInput(s.temperature_c, units), end: tempInput(s.end_temperature_c ?? null, units) })) }); } }}>
              <option value="">Fermentation profile…</option>
              {FERMENTATION_PRESETS.map((p, i) => <option key={p.name} value={i}>{p.name}</option>)}
            </select>
          </label>
          {ferm && <label>Profile name<input value={ferm.profile} maxLength={120} onChange={(e) => setFerm({ ...ferm, profile: e.target.value })} /></label>}
        </div>
        {ferm && (
          <div className="step-rows">
            <div className="step-row step-head"><span>Step</span><span>Days</span><span>Start {t}</span><span>End {t}</span><span /></div>
            {ferm.steps.map((step, index) => {
              const set = (patch: Partial<typeof step>) => setFerm({ ...ferm, steps: ferm.steps.map((s, i) => (i === index ? { ...s, ...patch } : s)) });
              return (
                <div className="step-row ferm-row" key={index}>
                  <input aria-label="Fermentation step name" value={step.name} onChange={(e) => set({ name: e.target.value })} />
                  <input aria-label={`Fermentation step ${index + 1} days`} inputMode="decimal" value={step.days} onChange={(e) => set({ days: e.target.value })} />
                  <input aria-label={`Fermentation step ${index + 1} temperature`} inputMode="decimal" value={step.temp} onChange={(e) => set({ temp: e.target.value })} />
                  <input aria-label={`Fermentation step ${index + 1} end temperature`} inputMode="decimal" placeholder="same" value={step.end} onChange={(e) => set({ end: e.target.value })} />
                  <button type="button" className="row-remove" aria-label="Remove fermentation step" onClick={() => setFerm({ ...ferm, steps: ferm.steps.filter((_, i) => i !== index) })}>×</button>
                </div>
              );
            })}
          </div>
        )}
        <div className="edit-buttons">
          <button type="button" className="tool-button" onClick={() => setFerm({ profile: ferm?.profile ?? "", steps: [...(ferm?.steps ?? []), { name: ferm?.steps.length ? "Conditioning" : "Primary", days: ferm?.steps.length ? "14" : "10", temp: units === "metric" ? (ferm?.steps.length ? "3" : "19") : (ferm?.steps.length ? "38" : "67"), end: "" }] })}>Add step</button>
          {ferm && <button type="button" className="tool-button" onClick={() => setFerm(null)}>Clear</button>}
        </div>
      </details>

      <details className="card compact-card" open={carb ? true : undefined}>
        <summary>Carbonation</summary>
        {!carb ? (
          <button type="button" className="tool-button" onClick={() => setCarb({ method: DEFAULT_CARBONATION.method, volumes: DEFAULT_CARBONATION.volumes, temp: tempInput(DEFAULT_CARBONATION.temperature_c, units), primer: "" })}>Add carbonation</button>
        ) : (
          <div className="process-fields">
            <label>Method
              <select value={carb.method} onChange={(e) => setCarb({ ...carb, method: e.target.value as Carbonation["method"], temp: e.target.value === "keg" ? tempInput(DEFAULT_CARBONATION.temperature_c, units) : (units === "metric" ? "20" : "68") })}>
                {CARBONATION_METHODS.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
              </select>
            </label>
            <label>CO₂ volumes<input inputMode="decimal" value={carb.volumes} onChange={(e) => setCarb({ ...carb, volumes: e.target.value })} /></label>
            <label>{carb.method === "keg" ? `Beer temp (${t})` : `Warmest beer temp (${t})`}<input inputMode="decimal" value={carb.temp} onChange={(e) => setCarb({ ...carb, temp: e.target.value })} /></label>
            {carb.method !== "keg" && (
              <label>Primer
                <select value={carb.primer || "corn_sugar"} onChange={(e) => setCarb({ ...carb, primer: e.target.value })}>
                  {PRIMERS.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
                </select>
              </label>
            )}
          </div>
        )}
      </details>

      <details className="card compact-card" open={starter ? true : undefined}>
        <summary>Yeast starter</summary>
        {!starter ? (
          <button type="button" className="tool-button" onClick={() => setStarter({ ...DEFAULT_STARTER })}>Add yeast plan</button>
        ) : (
          <div className="process-fields">
            <label>Yeast form
              <select value={starter.yeast_form} onChange={(e) => setStarter({ ...starter, yeast_form: e.target.value as "liquid" | "dry", cells_per_pack_billion: e.target.value === "dry" ? "200" : "100", use_starter: e.target.value === "dry" ? false : starter.use_starter })}>
                <option value="liquid">Liquid</option><option value="dry">Dry</option>
              </select>
            </label>
            <label>Packs<input inputMode="decimal" value={starter.packs} onChange={(e) => setStarter({ ...starter, packs: e.target.value })} /></label>
            <label>Billion cells per pack<input inputMode="decimal" value={starter.cells_per_pack_billion} onChange={(e) => setStarter({ ...starter, cells_per_pack_billion: e.target.value })} /></label>
            {starter.yeast_form === "liquid" && <label>Package date<input type="date" value={starter.package_date ?? ""} onChange={(e) => setStarter({ ...starter, package_date: e.target.value || null })} /></label>}
            <label>Pitch rate
              <select value={starter.pitch_rate} onChange={(e) => setStarter({ ...starter, pitch_rate: e.target.value })}>
                {PITCH_RATES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                {!PITCH_RATES.some((r) => r.value === starter.pitch_rate) && <option value={starter.pitch_rate}>{starter.pitch_rate}</option>}
              </select>
            </label>
            {starter.yeast_form === "liquid" && (
              <>
                <label className="check-label"><input type="checkbox" checked={starter.use_starter} onChange={(e) => setStarter({ ...starter, use_starter: e.target.checked })} />Make a starter</label>
                {starter.use_starter && (
                  <>
                    <label>Starter size ({units === "metric" ? "L" : "gal"})<input inputMode="decimal" value={units === "metric" ? starter.starter_liters : String(Math.round((Number(starter.starter_liters) / 3.785411784) * 100) / 100)} onChange={(e) => setStarter({ ...starter, starter_liters: units === "metric" ? e.target.value : String(Math.round(Number(e.target.value) * 3.785411784 * 100) / 100) })} /></label>
                    <label>Starter gravity<input inputMode="decimal" value={starter.starter_gravity} onChange={(e) => setStarter({ ...starter, starter_gravity: e.target.value })} /></label>
                    <label className="check-label"><input type="checkbox" checked={starter.stir_plate} onChange={(e) => setStarter({ ...starter, stir_plate: e.target.checked })} />Stir plate</label>
                  </>
                )}
              </>
            )}
          </div>
        )}
      </details>

      <details className="card compact-card" open={water ? true : undefined}>
        <summary>Water</summary>
        <div className="process-fields">
          <label>Target profile
            <select value="" onChange={(e) => { const profile = WATER_PROFILES[Number(e.target.value)]; if (profile) setWater({ profile_name: profile.name, source_name: water?.source_name ?? "", source: water?.source ?? blankIons(), target: ionsText(profile.target) }); }}>
              <option value="">Pick a target…</option>
              {WATER_PROFILES.map((p, i) => <option key={p.name} value={i}>{p.name} · {p.note}</option>)}
            </select>
          </label>
          {!water && <button type="button" className="tool-button" onClick={() => setWater({ profile_name: "", source_name: "", target: blankIons(), source: blankIons() })}>Enter my own</button>}
        </div>
        {water && (
          <>
            <div className="process-fields">
              <label>Target name<input value={water.profile_name} maxLength={120} onChange={(e) => setWater({ ...water, profile_name: e.target.value })} /></label>
              <label>Source water name<input value={water.source_name} maxLength={120} placeholder="Tap, RO, Charlestown…" onChange={(e) => setWater({ ...water, source_name: e.target.value })} /></label>
            </div>
            <div className="ion-grid" role="table" aria-label="Water ions (ppm)">
              <div role="row" className="water-head"><span>ppm</span>{IONS.map((i) => <span key={i.key}>{i.label}</span>)}</div>
              {(["source", "target"] as const).map((row) => (
                <div role="row" key={row}>
                  <strong>{row === "source" ? "Source" : "Target"}</strong>
                  {IONS.map((i) => <input key={i.key} aria-label={`${row} ${i.key}`} inputMode="decimal" value={water[row][i.key]} onChange={(e) => setWater({ ...water, [row]: { ...water[row], [i.key]: e.target.value } })} />)}
                </div>
              ))}
            </div>
            <button type="button" className="tool-button" onClick={() => setWater(null)}>Clear water</button>
          </>
        )}
      </details>
    </div>
  );
}
