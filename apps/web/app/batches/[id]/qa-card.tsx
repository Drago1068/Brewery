"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { QaResultBadge } from "@/app/components/qa-result";
import { apiFetch } from "@/lib/api";
import type { ListedBatch } from "@/lib/lab";
import { KIND_LABEL, type QaKind, type QaPanel, type QaPanelListed } from "@/lib/qa";

/** QA panels for one batch, and a form to start a new one. */
export function QaCard({ batchId, recipeName }: { batchId: string; recipeName: string | null }) {
  const router = useRouter();
  const [panels, setPanels] = useState<QaPanelListed[]>();
  const [batches, setBatches] = useState<ListedBatch[]>([]);
  const [kind, setKind] = useState<QaKind>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<QaPanelListed[]>(`/lab/qa-panels?batch_id=${batchId}`).then(setPanels).catch((cause: Error) => setError(cause.message));
  }, [batchId]);

  useEffect(() => {
    if (kind === "triangle" && batches.length === 0) apiFetch<ListedBatch[]>("/lab/batches").then(setBatches).catch(() => undefined);
  }, [kind, batches.length]);

  async function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const compare = String(form.get("compare") ?? "");
    setBusy(true);
    setError("");
    try {
      const panel = await apiFetch<QaPanel>(`/lab/batches/${batchId}/qa-panels`, {
        method: "POST",
        body: JSON.stringify({
          kind,
          held_on: form.get("held_on") || null,
          pass_percent: kind === "true_to_brand" ? Number(form.get("pass_percent") || 80) : 80,
          seats: kind === "triangle" ? Number(form.get("seats") || 12) : 12,
          compare_batch_id: compare && compare !== "other" ? compare : null,
          compare_label: compare === "other" ? String(form.get("compare_label") ?? "") : null,
        }),
      });
      router.push(`/qa/${panel.id}`);
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  const others = batches.filter((batch) => batch.id !== batchId);
  return (
    <section className="card" aria-labelledby="qa-heading">
      <div className="section-heading">
        <div><div className="eyebrow">Brewery QA</div><h2 id="qa-heading">QA panels <InfoTip topic="qaPanels" label="QA panels" /></h2></div>
        <Link className="tool-button" href="/qa">All panels</Link>
      </div>
      {panels && panels.length > 0 && (
        <div className="qa-list">
          {panels.map((panel) => (
            <Link key={panel.id} href={`/qa/${panel.id}`} className="qa-row">
              <strong>{panel.title}</strong>
              <span className="muted">{panel.held_on} · {panel.summary.responses} tasters{panel.status === "closed" ? " · closed" : ""}</span>
              <QaResultBadge kind={panel.kind} summary={panel.summary} />
            </Link>
          ))}
        </div>
      )}
      {!kind ? (
        <div className="qa-start">
          <button type="button" className="tool-button" onClick={() => setKind("true_to_brand")}>Start a true-to-brand panel</button>
          <button type="button" className="tool-button" onClick={() => setKind("triangle")}>Start a triangle test</button>
        </div>
      ) : (
        <form className="batch-form qa-form" onSubmit={start}>
          <p className="full muted">
            {kind === "true_to_brand"
              ? `Each taster says whether this batch tastes like ${recipeName ?? "the brand"} should, and ticks any off-flavors.`
              : "Each taster gets three coded cups, two of one beer and one of the other, and picks the odd one."}
          </p>
          <label>Date<input name="held_on" type="date" defaultValue={new Date().toISOString().slice(0, 10)} /></label>
          {kind === "true_to_brand" ? (
            <label>Pass at (% true to brand)<input name="pass_percent" type="number" min="1" max="100" defaultValue={80} /></label>
          ) : (
            <>
              <label>Seats<input name="seats" type="number" min="3" max="60" defaultValue={12} /></label>
              <label className="full">Compare with
                <select name="compare" required defaultValue="">
                  <option value="" disabled>Pick a batch or a reference beer</option>
                  {others.map((batch) => <option key={batch.id} value={batch.id}>{batch.label}{batch.recipe_name ? ` (${batch.recipe_name})` : ""}</option>)}
                  <option value="other">Another beer (type its name)</option>
                </select>
              </label>
              <label className="full">Other beer name<input name="compare_label" maxLength={160} placeholder="Only if you picked Another beer, e.g. Batch 40 from the bright tank" /></label>
            </>
          )}
          {error && <p className="field-error full" role="alert">{error}</p>}
          <div className="full qa-start">
            <button className="primary" disabled={busy}>{`Start ${KIND_LABEL[kind].toLowerCase()}`}</button>
            <button type="button" className="tool-button" onClick={() => setKind(undefined)}>Cancel</button>
          </div>
        </form>
      )}
      {!kind && error && <p className="field-error" role="alert">{error}</p>}
    </section>
  );
}
