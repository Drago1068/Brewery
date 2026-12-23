"use client";

import { ChangeEvent, useState } from "react";

import { apiFetch } from "@/lib/api";
import { logTime, parseTiltLog, type TiltGroup } from "@/lib/fermenting";
import { InfoTip } from "@/app/components/info-tip";

/** Two ways in for a Tilt: a link it sends to by itself, or a log file saved from its app. */
export function TiltPanel({ batchId, imported, connected, onChange }: { batchId: string; imported: number; connected: boolean; onChange: () => Promise<void> }) {
  const [link, setLink] = useState("");
  const [copied, setCopied] = useState(false);
  const [groups, setGroups] = useState<TiltGroup[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const url = `/lab/batches/${batchId}`;

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await action();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const showLink = (renew = false) => run(async () => {
    const { path } = await apiFetch<{ path: string }>(`${url}/tilt-link${renew ? "?renew=true" : ""}`, { method: "POST" });
    setLink(window.location.origin + path);
    setCopied(false);
  });
  const copy = () => run(async () => {
    if (!navigator.clipboard) throw new Error("This browser can't copy for you. Press and hold the link to copy it.");
    await navigator.clipboard.writeText(link);
    setCopied(true);
  });
  const save = async (group: TiltGroup) => {
    const { added, skipped } = await apiFetch<{ added: number; skipped: number }>(`${url}/readings/import`, { method: "POST", body: JSON.stringify({ readings: group.rows }) });
    setGroups([]);
    setMessage(`Added ${added} readings${skipped ? `; ${skipped} were already here` : ""}.`);
    await onChange();
  };
  const pick = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    void run(async () => {
      const found = parseTiltLog(await file.text());
      // A log with several Tilts or beers in it needs the brewer to say which is this batch.
      if (found.length > 1) setGroups(found);
      else await save(found[0]);
    });
  };
  const undo = () => run(async () => {
    await apiFetch(`${url}/readings/import`, { method: "DELETE" });
    setMessage("Imported readings removed.");
    await onChange();
  });

  return (
    <section className="card compact-card" aria-labelledby="tilt-heading">
      <h2 id="tilt-heading">Tilt <InfoTip topic="tilt" label="Tilt readings" /></h2>
      <div className="button-row">
        {!link && <button type="button" className="tool-button" disabled={busy} onClick={() => showLink()}>{connected ? "Show Tilt link" : "Connect a Tilt"}</button>}
        <label className="tool-button file-button">Import a Tilt log file<input type="file" accept=".csv,.txt,text/csv" disabled={busy} onChange={pick} /></label>
        {imported > 0 && <button type="button" className="tool-button danger" disabled={busy} onClick={undo}>Remove {imported} imported readings</button>}
      </div>
      {groups.length > 0 && (
        <div role="group" aria-label="Which Tilt">
          <p>This file has more than one log. Which one is this batch?</p>
          <div className="button-row">
            {groups.map((group) => (
              <button type="button" className="tool-button" key={group.name} disabled={busy} onClick={() => run(() => save(group))}>
                {group.name} ({group.rows.length} readings, {logTime(group.rows[0].taken_at)} to {logTime(group.rows[group.rows.length - 1].taken_at)})
              </button>
            ))}
          </div>
        </div>
      )}
      {message && <p className="ok-text" role="status">{message}</p>}
      {error && <p className="field-error" role="alert">{error}</p>}
      {link && (
        <div className="tilt-link">
          <p>In the Tilt app&apos;s logging settings, turn on <strong>Use Custom Cloud URL</strong>, paste this link, and log every 15 minutes or more. The phone running the Tilt app must be able to reach this app (same home network).</p>
          <code>{link}</code>
          <div className="button-row">
            <button type="button" className="tool-button primary-tool" disabled={busy} onClick={copy}>{copied ? "Copied" : "Copy link"}</button>
            <button type="button" className="tool-button" disabled={busy} onClick={() => showLink(true)}>Make a new link (old one stops working)</button>
          </div>
        </div>
      )}
    </section>
  );
}
