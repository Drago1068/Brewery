"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { ApiError, apiFetch } from "@/lib/api";
import type { Place } from "@/lib/stock";

/** Storage places: add, rename, remove. Removing one keeps the stock. */
export default function PlacesPage() {
  const router = useRouter();
  const [places, setPlaces] = useState<Place[]>();
  const [name, setName] = useState("");
  const [editing, setEditing] = useState<{ id: string; name: string }>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<Place[]>("/stock/places").then(setPlaces).catch((reason) => {
      if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
      else setError("Could not load your storage places.");
    });
  }, [router]);

  async function run(path: string, method: string, body?: object) {
    setError("");
    setBusy(true);
    try {
      setPlaces(await apiFetch<Place[]>(path, { method, body: body && JSON.stringify(body) }));
      return true;
    } catch (cause) {
      setError((cause as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (await run("/stock/places", "POST", { name })) setName("");
  }

  async function rename(event: FormEvent) {
    event.preventDefault();
    if (editing && (await run(`/stock/places/${editing.id}`, "PATCH", { name: editing.name }))) setEditing(undefined);
  }

  return (
    <div className="page-shell compact-page stock-page">
      <p className="crumb"><Link href="/stock">Inventory</Link></p>
      <div className="list-head"><h1>Storage <InfoTip topic="places" label="storage places" /></h1></div>
      <form className="picker-search place-add" onSubmit={add}>
        <input aria-label="New storage place" required maxLength={160} value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Chest freezer" />
        <button className="tool-button primary-tool" disabled={busy}>Add place</button>
      </form>
      {error && <p className="field-error" role="alert">{error}</p>}
      {places && (
        <ul className="recipe-table lot-list" aria-label="Storage places">
          {places.length === 0 && <li className="empty-row">No storage places yet.</li>}
          {places.map((place) => (
            <li key={place.id} className="lot-row">
              {editing?.id === place.id ? (
                <form className="picker-search" onSubmit={rename}>
                  <input autoFocus aria-label={`New name for ${place.name}`} required maxLength={160} value={editing.name} onChange={(event) => setEditing({ id: place.id, name: event.target.value })} />
                  <button className="tool-button primary-tool" disabled={busy}>Save</button>
                  <button type="button" className="tool-button" onClick={() => setEditing(undefined)}>Cancel</button>
                </form>
              ) : (
                <div className="lot-head">
                  <span><strong>{place.name}</strong> <span className="muted small">{place.in_stock} in stock</span></span>
                  <span className="place-actions">
                    <button type="button" className="link-button" onClick={() => setEditing({ id: place.id, name: place.name })}>Rename</button>
                    <button type="button" className="link-button" disabled={busy} onClick={() => run(`/stock/places/${place.id}`, "DELETE")}>Remove</button>
                  </span>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
