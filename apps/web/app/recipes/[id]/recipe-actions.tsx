"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { apiFetch } from "@/lib/api";
import { versionLabel, type VersionSummary } from "@/lib/recipeEdit";

/** Version picker plus Edit / Copy / Delete, as in Brewfather's recipe toolbar.
 * Edit always saves a new version; older versions stay as they were. */
export function RecipeActions({ recipeId, versionId, name }: { recipeId: string; versionId: string; name: string }) {
  const router = useRouter();
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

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
        <Link className="tool-button" href={`/recipes/${versionId}/edit`}>Edit</Link>
        <button type="button" className="tool-button" disabled={busy} onClick={copy}>Copy</button>
        <button type="button" className="tool-button danger" disabled={busy} onClick={() => setConfirming(!confirming)}>Delete</button>
      </div>
      {latest && current && latest.version_id !== versionId && (
        <p className="small muted">Older version. Edit saves a new v{latest.version_number + 1} from this one.</p>
      )}
      {current?.change_note && <p className="small muted">Changes: {current.change_note}</p>}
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
