"use client";

import { FormEvent, useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { formatDescriptors, parseDescriptors, type SensoryTargetFull } from "@/lib/lab";
import { InfoTip } from "@/app/components/info-tip";

const FIELDS = [
  { key: "summary", label: "In one line", placeholder: "Soft, juicy, low bitterness, hazy" },
  { key: "aroma", label: "Aroma", placeholder: "Big citrus and stone fruit, no grassiness" },
  { key: "appearance", label: "Appearance", placeholder: "Pale straw, opaque haze, white head" },
  { key: "flavor", label: "Flavor", placeholder: "Mango and orange, finish soft not bitter" },
  { key: "mouthfeel", label: "Mouthfeel", placeholder: "Full, pillowy, moderate carbonation" },
] as const;

/** What this recipe version should taste like; tastings rate how close a batch came. */
export function TasteTarget({ versionId }: { versionId: string }) {
  const [target, setTarget] = useState<SensoryTargetFull | null>();
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<SensoryTargetFull>(`/lab/recipe-versions/${versionId}/sensory-target`)
      .then(setTarget)
      .catch((cause: Error) => {
        if (cause instanceof ApiError && cause.status === 404) setTarget(null);
        else setError(cause.message);
      });
  }, [versionId]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim() || null;
    setError("");
    try {
      const body = {
        ...Object.fromEntries(FIELDS.map((field) => [field.key, text(field.key)])),
        descriptors: parseDescriptors(String(form.get("descriptors") ?? "")),
      };
      setBusy(true);
      setTarget(
        await apiFetch<SensoryTargetFull>(`/lab/recipe-versions/${versionId}/sensory-target`, {
          method: "PUT",
          body: JSON.stringify(body),
        }),
      );
      setEditing(false);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" aria-labelledby="target-heading">
      <div className="section-heading">
        <div><div className="eyebrow">Lab</div><h2 id="target-heading">Taste target <InfoTip topic="target" label="taste target" /></h2></div>
        {target !== undefined && !editing && <button className="secondary dark" onClick={() => setEditing(true)}>{target ? "Edit" : "Write target"}</button>}
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
      {target === undefined && !error && <p className="muted">Loading…</p>}
      {target === null && !editing && <p className="muted">No target yet. Write what this beer should taste like, so each tasting can say how close a batch came.</p>}
      {target && !editing && (
        <dl className="target-list">
          {FIELDS.filter((field) => target[field.key]).map((field) => (
            <div key={field.key}><dt>{field.label}</dt><dd>{target[field.key]}</dd></div>
          ))}
          {target.descriptors.length > 0 && <div><dt>Descriptors (0-5)</dt><dd>{formatDescriptors(target.descriptors)}</dd></div>}
        </dl>
      )}
      {editing && (
        <form className="tasting-form" onSubmit={save}>
          {FIELDS.map((field) => (
            <label key={field.key}>{field.label}
              <textarea name={field.key} rows={field.key === "summary" ? 1 : 2} maxLength={2000} defaultValue={target?.[field.key] ?? ""} placeholder={field.placeholder} />
            </label>
          ))}
          <label>Descriptors with intensity 0-5
            <input name="descriptors" defaultValue={target ? formatDescriptors(target.descriptors) : ""} placeholder="citrus 4, stone fruit 4, pine 1, bitterness 2" />
          </label>
          <div className="button-row">
            <button className="primary" disabled={busy}>Save target</button>
            <button type="button" className="secondary dark" onClick={() => setEditing(false)}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
}
