"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

export type SaveChoice = { name: string; separate: boolean; note: string };

/** Save a changed recipe: keep the name for the next version, or change it for a separate
 * recipe. The version you started from is never overwritten. With `summary` (the editor)
 * the history note can be typed, and a new name can rename the recipe instead. */
export function SaveAs({ name, style, busy, summary, startNote = "", startName = name, startRename = false, onSave }: {
  name: string;
  style: string;
  busy: boolean;
  summary?: string;
  startNote?: string;
  startName?: string;
  startRename?: boolean;
  onSave: (choice: SaveChoice) => Promise<string | undefined>;
}) {
  const router = useRouter();
  const [typed, setTyped] = useState(startName);
  const [note, setNote] = useState(startNote);
  const [rename, setRename] = useState(startRename);
  const editor = summary !== undefined;
  const same = typed.trim() === name.trim();
  const separate = !same && !rename;

  async function save(event: FormEvent) {
    event.preventDefault();
    const versionId = await onSave({ name: typed.trim(), separate, note: note.trim() || (summary ?? "") });
    if (versionId) router.push(`/recipes/${versionId}`);
  }

  return (
    <form className="save-as" onSubmit={save}>
      <label>Recipe name<input value={typed} onChange={(event) => setTyped(event.target.value)} maxLength={160} required autoFocus /></label>
      {editor && <label>What changed<input value={note} onChange={(event) => setNote(event.target.value)} maxLength={500} placeholder={summary} /></label>}
      <button className="primary" disabled={busy || !typed.trim()}>{busy ? "Saving…" : separate ? "Save new recipe" : "Save new version"}</button>
      {editor && !same && <label className="save-rename"><input type="checkbox" checked={rename} onChange={(event) => setRename(event.target.checked)} /> Rename {name} instead of making a separate recipe</label>}
      <p className="small muted">{separate ? `New name: saved as a separate recipe. ${name} stays as it is.` : `${same ? "Same name: saved" : "Saved"} as the next version of ${name}${same ? "" : ", which gets the new name"}. The version you have now is kept.`}{style && ` The style is saved as ${style}.`}</p>
    </form>
  );
}
