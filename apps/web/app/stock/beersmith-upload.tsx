"use client";

import { ChangeEvent, useRef, useState } from "react";

import { apiFetch } from "@/lib/api";
import { beerSmithSummary, type BeerSmithImportResult } from "@/lib/stock";

function base64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.onerror = () => reject(new Error(`Could not read ${file.name}`));
    reader.readAsDataURL(file);
  });
}

/** Pick BeerSmith's Grain/Hops/Yeast/Misc.bsmx (or a backup .zip) to bring in its inventory amounts. */
export function BeerSmithUpload({ onDone }: { onDone: (message: string) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (!files.length) return;
    setBusy(true);
    try {
      const payload = await Promise.all(files.map(async (file) => ({ name: file.name, content_base64: await base64(file) })));
      const result = await apiFetch<BeerSmithImportResult>("/stock/beersmith-import", { method: "POST", body: JSON.stringify({ files: payload }) });
      onDone(beerSmithSummary(result));
    } catch (cause) {
      onDone(`Import failed: ${(cause as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className="tool-button" disabled={busy} onClick={() => input.current?.click()}>{busy ? "Importing…" : "Update from BeerSmith"}</button>
      <input ref={input} type="file" multiple accept=".bsmx,.zip,.bsbackup" hidden onChange={upload} aria-label="BeerSmith ingredient files" />
    </>
  );
}
