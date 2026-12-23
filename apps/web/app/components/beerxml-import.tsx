"use client";

import Link from "next/link";
import { ChangeEvent, useRef, useState } from "react";

import { apiFetch } from "@/lib/api";

export type ImportResult = { created: { name: string; version_id: string }[]; skipped: { name: string; reason: string }[]; ingredients_added: number; equipment: string };
export type ImportOutcome = { result?: ImportResult; error?: string };

/** Import recipes from BeerXML (Brewfather, Grainfather, BeerSmith "Export > BeerXML"). */
export function BeerXmlImport({ onDone }: { onDone: (outcome: ImportOutcome) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setBusy(true);
    try {
      const xml = await file.text();
      onDone({ result: await apiFetch<ImportResult>("/beerxml/import", { method: "POST", body: JSON.stringify({ xml }) }) });
    } catch (cause) {
      onDone({ error: (cause as Error).message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className="tool-button" disabled={busy} onClick={() => input.current?.click()}>{busy ? "Importing…" : "Import BeerXML"}</button>
      <input ref={input} type="file" accept=".xml,text/xml,application/xml" hidden aria-label="BeerXML file" onChange={upload} />
    </>
  );
}

/** What the import did, with links to the new recipes. */
export function ImportNote({ outcome, onClose }: { outcome: ImportOutcome; onClose: () => void }) {
  const result = outcome.result;
  return (
    <div className={outcome.error ? "alert error import-result" : "alert import-result"} role="status">
      {outcome.error ?? (result && (
        <>
          Imported {result.created.length} recipe{result.created.length === 1 ? "" : "s"} on {result.equipment}
          {result.ingredients_added > 0 && `, and added ${result.ingredients_added} new ingredient${result.ingredients_added === 1 ? "" : "s"} to your library`}.
          {result.created.slice(0, 5).map((r) => <span key={r.version_id}> <Link href={`/recipes/${r.version_id}`}>{r.name}</Link></span>)}
          {result.skipped.length > 0 && <div>Skipped: {result.skipped.map((s) => `${s.name} (${s.reason})`).join("; ")}</div>}
        </>
      ))}
      <button type="button" className="row-remove" aria-label="Close" onClick={onClose}>×</button>
    </div>
  );
}
