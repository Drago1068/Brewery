"use client";

import { useState } from "react";

const REASONS = ["Started by mistake", "Brewing another day", "Equipment problem", "Missing ingredients"];

/** "Cancel brew" with an inline confirm (no pop-ups), like the recipe delete. The reason is kept
 * in the audit log; a quick-pick fills it in one tap. */
export function CancelBrew({ what, onConfirm }: { what: string; onConfirm: (reason: string) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function confirm() {
    setBusy(true);
    setError("");
    try {
      await onConfirm(reason.trim() || "Cancelled by brewer");
    } catch (cause) {
      setError((cause as Error).message || "Could not cancel the brew.");
      setBusy(false);
    }
  }

  if (!open) {
    return <button type="button" className="tool-button danger cancel-brew-button" onClick={() => setOpen(true)}>Cancel brew</button>;
  }
  return (
    <div className="cancel-brew" role="group" aria-label="Cancel brew">
      <strong>Cancel this brew?</strong>
      <p className="small">{what}</p>
      <div className="choices">
        {REASONS.map((item) => (
          <button type="button" key={item} className={`chip ${reason === item ? "selected" : ""}`} aria-pressed={reason === item} onClick={() => setReason(item)}>{item}</button>
        ))}
      </div>
      <label>Reason (optional)<input value={reason} maxLength={300} onChange={(event) => setReason(event.target.value)} /></label>
      {error && <p className="field-error" role="alert">{error}</p>}
      <div className="review-actions">
        <button type="button" className="tool-button danger-solid" disabled={busy} onClick={confirm}>{busy ? "Cancelling…" : "Yes, cancel this brew"}</button>
        <button type="button" className="tool-button" disabled={busy} onClick={() => { setOpen(false); setError(""); }}>Keep brewing</button>
      </div>
    </div>
  );
}
