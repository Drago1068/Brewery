"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { apiFetch } from "@/lib/api";
import { isActive, type Batch } from "@/lib/lab";

function localDate() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/** Starts a batch of this version and opens its brew day, or goes back to the one in progress. */
export function StartBrew({ versionId, batches }: { versionId: string; batches: Batch[] }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const today = localDate();
  // A batch still waiting for its OG is the one being brewed.
  const open = batches.filter((batch) => isActive(batch) && !batch.og).at(-1);

  async function start() {
    setBusy(true);
    setError("");
    try {
      const created = await apiFetch<{ id: string }>("/lab/batches", {
        method: "POST",
        body: JSON.stringify({ recipe_version_id: versionId, label: `Brew ${today}`, brew_date: today }),
      });
      router.push(`/batches/${created.id}/brew-day`);
    } catch (reason) {
      setError((reason as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="start-brew">
      {open && <button type="button" className="tool-button primary-tool" onClick={() => router.push(`/batches/${open.id}/brew-day`)}>Continue {open.label}</button>}
      <button type="button" className={`tool-button${open ? "" : " primary-tool"}`} disabled={busy} onClick={start}>{open ? "Start another" : "Start brew day"}</button>
      {error && <p className="field-error" role="alert">{error}</p>}
    </div>
  );
}
