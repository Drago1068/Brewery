"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { EQUIPMENT_FIELDS, EQUIPMENT_TEMPLATES, fromDisplay, toDisplay, type EquipmentProfile } from "@/lib/equipment";
import { clientStorage, loadUnits } from "@/lib/settings";
import { InfoTip } from "@/app/components/info-tip";

/** BeerSmith's Equipment list: one default profile new recipes start with, pick
 * another from the list, edit numbers, or add one from a common template. */
export default function EquipmentPage() {
  const router = useRouter();
  const [profiles, setProfiles] = useState<EquipmentProfile[]>();
  const [editing, setEditing] = useState<string>("");
  const [adding, setAdding] = useState(false);
  const [template, setTemplate] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [units] = useState(() => loadUnits(clientStorage()));

  function load() {
    return apiFetch<EquipmentProfile[]>("/equipment-profiles")
      .then(setProfiles)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError((reason as Error).message);
      });
  }
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function send(path: string, method: string, body: object) {
    setBusy(true);
    setError("");
    try {
      await apiFetch(path, { method, body: JSON.stringify(body) });
      await load();
      return true;
    } catch (reason) {
      setError((reason as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  function readForm(event: FormEvent<HTMLFormElement>) {
    const form = new FormData(event.currentTarget);
    const body: Record<string, unknown> = { name: String(form.get("name") ?? "").trim() };
    for (const field of EQUIPMENT_FIELDS) {
      const raw = String(form.get(field.key) ?? "").trim();
      if (raw === "") continue;
      body[field.key] = fromDisplay(field, raw, units);
    }
    return body;
  }

  async function save(event: FormEvent<HTMLFormElement>, profile: EquipmentProfile) {
    event.preventDefault();
    if (await send(`/equipment-profiles/${profile.id}`, "PATCH", readForm(event))) setEditing("");
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = readForm(event);
    if (await send("/equipment-profiles", "POST", { preferred_volume_unit: units === "metric" ? "L" : "gal", preferred_temperature_unit: units === "metric" ? "degC" : "degF", ...body })) setAdding(false);
  }

  const fields = (profile: Partial<EquipmentProfile>) => (
    <div className="lot-fields">
      <label>Name<input name="name" required maxLength={160} defaultValue={profile.name ?? ""} /></label>
      {EQUIPMENT_FIELDS.map((field) => (
        <label key={field.key}>{field.label} ({field.unit(units)})
          <input name={field.key} inputMode="decimal" required={field.required} defaultValue={toDisplay(field, profile[field.key], units)} />
        </label>
      ))}
    </div>
  );

  if (!profiles) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading equipment…</p>}</div>;
  const chosen = EQUIPMENT_TEMPLATES[template];

  return (
    <div className="page-shell compact-page equipment-page">
      <div className="list-head">
        <h1>Equipment <InfoTip topic="equipmentList" label="equipment" /> <span className="muted">{profiles.length}</span></h1>
        <button type="button" className="tool-button primary-tool" onClick={() => setAdding((on) => !on)}>{adding ? "Close" : "Add profile"}</button>
      </div>
      <p className="muted small">The default profile is what new recipes start with, and what a recipe without equipment gets when you edit it. Pick another one on any recipe&apos;s Edit screen.</p>
      {error && <div className="alert error" role="alert">{error}</div>}

      {adding && (
        <form className="card compact-card lot-form" onSubmit={create} key={template}>
          <label>Start from
            <select value={template} onChange={(e) => setTemplate(Number(e.target.value))}>
              {EQUIPMENT_TEMPLATES.map((item, index) => <option key={item.name} value={index}>{item.name}</option>)}
            </select>
          </label>
          {fields(chosen)}
          <div className="edit-buttons"><button className="primary" disabled={busy}>Save profile</button></div>
        </form>
      )}

      <div className="equipment-list">
        {profiles.length === 0 && <div className="card compact-card muted">No equipment yet. Add one from a template above; BeerSmith imports add yours automatically.</div>}
        {profiles.map((profile) => (
          <section key={profile.id} className={`card compact-card equipment-card ${profile.is_default ? "is-default" : ""}`} aria-label={profile.name}>
            <div className="equipment-head">
              <div>
                <strong>{profile.name}</strong>
                {profile.is_default && <span className="badge">Default</span>}
                <div className="muted small">{profile.recipe_count} recipe version{profile.recipe_count === 1 ? "" : "s"}</div>
              </div>
              <div className="edit-buttons">
                {!profile.is_default && <button type="button" className="tool-button" disabled={busy} onClick={() => send(`/equipment-profiles/${profile.id}`, "PATCH", { is_default: true })}>Make default</button>}
                <button type="button" className="tool-button" onClick={() => setEditing(editing === profile.id ? "" : profile.id)}>{editing === profile.id ? "Cancel" : "Edit"}</button>
              </div>
            </div>
            {editing === profile.id ? (
              <form className="lot-form" onSubmit={(event) => save(event, profile)}>
                {fields(profile)}
                <p className="muted small">Saved recipe versions keep the numbers they were calculated with; the next edit of a recipe uses these.</p>
                <div className="edit-buttons"><button className="primary" disabled={busy}>Save changes</button></div>
              </form>
            ) : (
              <dl className="spec-list">
                {EQUIPMENT_FIELDS.filter((field) => field.summary).map((field) => (
                  <div key={field.key}><dt>{field.label}</dt><dd>{toDisplay(field, profile[field.key], units) || "–"} {field.unit(units)}</dd></div>
                ))}
              </dl>
            )}
          </section>
        ))}
      </div>
    </div>
  );
}
