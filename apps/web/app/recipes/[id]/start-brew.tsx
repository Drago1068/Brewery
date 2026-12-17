"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { newOperationId } from "@/lib/brew";

/** The guided brew-session screen (moved here from the old recipe cards). */
export function StartBrew({ versionId }: { versionId: string }) {
  const router = useRouter();
  const [activeId, setActiveId] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<{ id: string } | null>("/brew-sessions/active").then((active) => setActiveId(active?.id)).catch(() => undefined);
  }, []);

  async function start() {
    setBusy(true);
    setError("");
    try {
      const created = await apiFetch<{ id: string }>("/brew-sessions", {
        method: "POST",
        body: JSON.stringify({ recipe_version_id: versionId, operation_id: newOperationId() }),
      });
      const details = await apiFetch<{ revision: number }>(`/brew-sessions/${created.id}`);
      await apiFetch(`/brew-sessions/${created.id}/start`, {
        method: "POST",
        body: JSON.stringify({ operation_id: newOperationId(), expected_revision: details.revision }),
      });
      router.push(`/brew/${created.id}`);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Brew session could not start.");
      setBusy(false);
    }
  }

  return (
    <div className="start-brew">
      <span className="small muted">Guided brew session (timers, readings):</span>
      {activeId
        ? <button type="button" className="tool-button" onClick={() => router.push(`/brew/${activeId}`)}>Resume active brew</button>
        : <button type="button" className="tool-button" disabled={busy} onClick={start}>Start brew session</button>}
      {error && <p className="field-error" role="alert">{error}</p>}
    </div>
  );
}
