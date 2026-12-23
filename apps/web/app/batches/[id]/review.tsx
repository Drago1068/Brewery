"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";

import { apiFetch } from "@/lib/api";
import { formatGravity, sgToPlato, type GravityUnit } from "@/lib/gravity";
import { PACKAGING, parseGravity, stars, type Batch, type Packaging } from "@/lib/lab";
import { InfoTip } from "@/app/components/info-tip";

function today() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function gravityText(value: string | null, unit: GravityUnit): string {
  if (!value) return "";
  return unit === "plato" ? sgToPlato(Number(value)).toFixed(1) : Number(value).toFixed(3);
}

/** Package & review: packaging date/type, final gravity, 1–5 stars, a written review and batch notes.
 * Saving a packaged date moves the batch from Active Brews to Batches. */
export function ReviewCard({ batch, gravityUnit, onSaved }: { batch: Batch; gravityUnit: GravityUnit; onSaved: (batch: Batch) => void }) {
  const [editing, setEditing] = useState(false);
  const [packagedOn, setPackagedOn] = useState(batch.packaged_on ?? "");
  const [packaging, setPackaging] = useState<Packaging | "">(batch.packaging ?? "");
  const [fg, setFg] = useState(gravityText(batch.fg, gravityUnit));
  const [rating, setRating] = useState<number | null>(batch.rating ?? null);
  const [review, setReview] = useState(batch.review ?? "");
  const [notes, setNotes] = useState(batch.notes ?? "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    try {
      const body = {
        packaged_on: packagedOn || null,
        packaging: packaging || null,
        fg: parseGravity(fg, gravityUnit, "Final gravity"),
        rating,
        review: review.trim() || null,
        notes: notes.trim() || null,
      };
      setBusy(true);
      const saved = await apiFetch<Batch>(`/lab/batches/${batch.id}`, { method: "PATCH", body: JSON.stringify(body) });
      onSaved(saved);
      setEditing(false);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const packagingLabel = PACKAGING.find((item) => item.key === batch.packaging)?.label;

  return (
    <section className="card" aria-labelledby="review-heading">
      <div className="section-heading">
        <div><div className="eyebrow">{batch.packaged_on ? "Completed" : "When it is kegged or bottled"}</div><h2 id="review-heading">Package &amp; review <InfoTip topic="review" label="package and review" /></h2></div>
        {!editing && <button type="button" className="tool-button" onClick={() => setEditing(true)}>{batch.packaged_on ? "Edit" : "Package & review"}</button>}
      </div>
      {!editing && !batch.packaged_on ? (
        <p className="muted">Still fermenting or conditioning. When it is packaged, record the date, final gravity, a 1–5 star rating and your review; the batch then moves to Batches.</p>
      ) : !editing ? (
        <div className="review-summary">
          <p>
            <span className="stars" aria-label={batch.rating ? `${batch.rating} of 5 stars` : "Not rated"}>{batch.rating ? stars(batch.rating) : "Not rated"}</span>
            {" · "}Packaged {batch.packaged_on}{packagingLabel ? ` in ${packagingLabel.toLowerCase()}` : ""}
            {batch.fg ? ` · FG ${formatGravity(batch.fg, gravityUnit)}` : ""}
          </p>
          {batch.review && <p className="review-text">{batch.review}</p>}
          {batch.notes && <p className="muted"><strong>Notes:</strong> {batch.notes}</p>}
          <p className="small muted">Listed under <Link href="/batches">Batches</Link>. Add tastings below as the beer changes.</p>
        </div>
      ) : (
        <form className="review-form" onSubmit={save}>
          <div className="review-grid">
            <label>Packaged on
              <input type="date" value={packagedOn} onChange={(event) => setPackagedOn(event.target.value)} />
            </label>
            <label>Packaging
              <select value={packaging} onChange={(event) => setPackaging(event.target.value as Packaging | "")}>
                <option value="">Not set</option>
                {PACKAGING.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
              </select>
            </label>
            <label>Final gravity {gravityUnit === "plato" ? "(°P)" : "(SG)"}
              <input inputMode="decimal" value={fg} onChange={(event) => setFg(event.target.value)} placeholder={gravityUnit === "plato" ? "2.5" : "1.010"} />
            </label>
            <div className="review-grid-cell">
              <span className="field-label">Rating</span>
              <div className="star-input" role="radiogroup" aria-label="Rating">
                {[1, 2, 3, 4, 5].map((value) => (
                  <button type="button" key={value} role="radio" aria-checked={rating === value} aria-label={`${value} star${value > 1 ? "s" : ""}`}
                    className={rating !== null && value <= rating ? "on" : ""} onClick={() => setRating(rating === value ? null : value)}>★</button>
                ))}
              </div>
            </div>
          </div>
          {!packagedOn && <button type="button" className="tool-button" onClick={() => setPackagedOn(today())}>Packaged today</button>}
          <label>Review: how did it turn out, what would you change next time?
            <textarea rows={3} value={review} maxLength={8000} onChange={(event) => setReview(event.target.value)} />
          </label>
          <label>Batch notes and comments
            <textarea rows={2} value={notes} maxLength={4000} onChange={(event) => setNotes(event.target.value)} />
          </label>
          {error && <p className="field-error" role="alert">{error}</p>}
          <div className="review-actions">
            <button className="primary" style={{ width: "auto" }} disabled={busy}>{packagedOn && !batch.packaged_on ? "Save and move to Batches" : "Save"}</button>
            <button type="button" className="tool-button" onClick={() => setEditing(false)}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
}
