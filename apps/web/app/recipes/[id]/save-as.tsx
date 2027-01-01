"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

/** Save what the sliders changed: keep the name for the next version, or change it for a
 * separate recipe. The recipe on the page is never overwritten. */
export function SaveAs({ name, style, busy, onSave }: { name: string; style: string; busy: boolean; onSave: (name: string) => Promise<string | undefined> }) {
  const router = useRouter();
  const [typed, setTyped] = useState(name);
  const same = typed.trim() === name.trim();

  async function save(event: FormEvent) {
    event.preventDefault();
    const versionId = await onSave(typed);
    if (versionId) router.push(`/recipes/${versionId}`);
  }

  return (
    <form className="save-as" onSubmit={save}>
      <label>Recipe name<input value={typed} onChange={(event) => setTyped(event.target.value)} maxLength={160} required autoFocus /></label>
      <button className="primary" disabled={busy || !typed.trim()}>{busy ? "Saving…" : same ? "Save new version" : "Save new recipe"}</button>
      <p className="small muted">{same ? `Same name: saved as the next version of ${name}. The version you have now is kept.` : `New name: saved as a separate recipe. ${name} stays as it is.`}{style && ` The style is saved as ${style}.`}</p>
    </form>
  );
}
