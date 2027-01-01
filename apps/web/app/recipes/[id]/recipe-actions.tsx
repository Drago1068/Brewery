"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { apiFetch } from "@/lib/api";
import { toDisplay, versionLabel, volumeToLiters, type VersionSummary } from "@/lib/recipeEdit";
import { clientStorage, loadUnits } from "@/lib/settings";

type Equipment = { id: string; name: string; is_default: boolean; default_batch_liters: string };

/** Version picker plus Edit / Copy / Delete, as in Brewfather's recipe toolbar.
 * Edit always saves a new version; older versions stay as they were. */
export function RecipeActions({ recipeId, versionId, name, equipmentId, editHref, onAiReview }: { recipeId: string; versionId: string; name: string; equipmentId?: string | null; editHref: string; onAiReview: () => void }) {
  const router = useRouter();
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [scaling, setScaling] = useState(false);
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [target, setTarget] = useState({ equipment: "", batch: "" });
  const [units] = useState(() => loadUnits(clientStorage()));
  const volumeUnit = units === "metric" ? "L" : "gal";

  useEffect(() => {
    apiFetch<VersionSummary[]>(`/recipes/${recipeId}/versions`).then(setVersions).catch(() => setVersions([]));
  }, [recipeId]);

  const current = versions.find((version) => version.version_id === versionId);
  const latest = versions[0];

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  const copy = () => run(async () => {
    const created = await apiFetch<{ version_id: string }>(`/recipe-versions/${versionId}/copy`, { method: "POST", body: "{}" });
    router.push(`/recipes/${created.version_id}`);
  });
  function openScale() {
    setConfirming(false);
    setScaling(!scaling);
    if (equipment.length) return;
    apiFetch<Equipment[]>("/equipment-profiles").then((profiles) => {
      setEquipment(profiles);
      const start = profiles.find((p) => p.id === equipmentId) ?? profiles.find((p) => p.is_default) ?? profiles[0];
      if (start) setTarget({ equipment: start.id, batch: toDisplay(start.default_batch_liters, units === "metric" ? "L" : "gal") });
    }).catch((cause: Error) => setError(cause.message));
  }
  function pickEquipment(id: string) {
    const profile = equipment.find((p) => p.id === id);
    setTarget({ equipment: id, batch: profile ? toDisplay(profile.default_batch_liters, units === "metric" ? "L" : "gal") : target.batch });
  }
  const scale = () => run(async () => {
    const liters = volumeToLiters(target.batch, units);
    if (!liters) throw new Error(`Batch size must be a number of ${volumeUnit} above 0.`);
    const scaled = await apiFetch<{ version_id: string }>(`/recipe-designs/${versionId}/clone`, {
      method: "POST",
      body: JSON.stringify({ target_batch_liters: liters, target_equipment_profile_id: target.equipment || null }),
    });
    router.push(`/recipes/${scaled.version_id}`);
  });
  const deleteRecipe = () => run(async () => {
    await apiFetch(`/recipes/${recipeId}`, { method: "DELETE" });
    router.push("/");
  });
  const deleteVersion = () => run(async () => {
    const next = await apiFetch<{ next_version_id: string }>(`/recipe-versions/${versionId}`, { method: "DELETE" });
    router.push(`/recipes/${next.next_version_id}`);
  });

  return (
    <div className="recipe-actions">
      <div className="recipe-toolbar">
        {versions.length > 1 ? (
          <select aria-label="Recipe version" value={versionId} onChange={(event) => router.push(`/recipes/${event.target.value}`)}>
            {versions.map((version) => <option key={version.version_id} value={version.version_id}>{versionLabel(version)}</option>)}
          </select>
        ) : (
          <span className="version-pill">v{current?.version_number ?? 1}</span>
        )}
        <Link className="tool-button" href={editHref}>Edit</Link>
        <button type="button" className="tool-button" onClick={onAiReview}>AI review</button>
        <button type="button" className="tool-button" disabled={busy} onClick={copy}>Copy</button>
        <button type="button" className="tool-button" disabled={busy} aria-expanded={scaling} onClick={openScale}>Scale</button>
        <Link className="tool-button" href={`/experiments/new?version=${versionId}`}>Experiment</Link>
        <Link className="tool-button" href={`/recipes/${versionId}/sheet`}>Brew sheet</Link>
        <a className="tool-button" href={`/api/v1/recipe-versions/${versionId}/beerxml`} download>BeerXML</a>
        <button type="button" className="tool-button danger" disabled={busy} onClick={() => { setScaling(false); setConfirming(!confirming); }}>Delete</button>
      </div>
      {latest && current && latest.version_id !== versionId && (
        <p className="small muted">Older version. Edit saves a new v{latest.version_number + 1} from this one.</p>
      )}
      {current?.change_note && <p className="small muted">Changes: {current.change_note}</p>}
      {scaling && (
        <div className="confirm-panel scale-panel" role="group" aria-label="Scale recipe">
          <select aria-label="Scale to equipment" value={target.equipment} onChange={(e) => pickEquipment(e.target.value)}>
            {equipment.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
          <label className="scale-batch"><input aria-label={`Scale to batch (${volumeUnit})`} inputMode="decimal" value={target.batch} onChange={(e) => setTarget({ ...target, batch: e.target.value })} /><span>{volumeUnit}</span></label>
          <button type="button" className="tool-button primary-tool" disabled={busy || !target.equipment} onClick={scale}>Save as next version</button>
          <span className="small muted">Grain follows the new efficiency; hops, yeast and salts scale with volume.</span>
        </div>
      )}
      {confirming && (
        <div className="confirm-panel" role="group" aria-label="Delete">
          <span>Delete {name}?</span>
          {versions.length > 1 && <button type="button" className="tool-button danger" disabled={busy || current?.brewed} onClick={deleteVersion}>Only v{current?.version_number}</button>}
          <button type="button" className="tool-button danger" disabled={busy} onClick={deleteRecipe}>{versions.length > 1 ? `All ${versions.length} versions` : "Delete recipe"}</button>
          <button type="button" className="tool-button" onClick={() => setConfirming(false)}>Cancel</button>
        </div>
      )}
      {error && <p className="field-error" role="alert">{error}</p>}
    </div>
  );
}
