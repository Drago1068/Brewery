"use client";

import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { InfoTip } from "@/app/components/info-tip";

type Suggestion = { area: string; change: string; why: string; confidence: "low" | "medium" | "high" };
type Review = {
  id: string;
  created_at: string;
  model: string;
  review: { summary: string; strengths: string[]; suggestions: Suggestion[]; watch_for: string[] };
};

/** Advice from the AI on this version. It never edits the recipe; you choose what to change. */
export function AiReview({ versionId }: { versionId: string }) {
  const [reviews, setReviews] = useState<Review[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<Review[]>(`/recipe-versions/${versionId}/ai-reviews`)
      .then(setReviews)
      .catch((cause: Error) => setError(cause.message));
  }, [versionId]);

  async function ask() {
    setError("");
    setBusy(true);
    try {
      const created = await apiFetch<Review>(`/recipe-versions/${versionId}/ai-reviews`, { method: "POST" });
      setReviews((current) => [created, ...current]);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "The review could not be created.");
    } finally {
      setBusy(false);
    }
  }

  const latest = reviews[0];
  return (
    <section className="card" aria-labelledby="ai-review-heading">
      <div className="section-heading">
        <div><div className="eyebrow">Advice only · never edits the recipe</div><h2 id="ai-review-heading">AI review <InfoTip topic="aiReview" label="AI review" /></h2></div>
        <button className="primary" onClick={ask} disabled={busy}>{busy ? "Reviewing… (can take a few minutes)" : latest ? "Review again" : "Ask for a review"}</button>
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
      {!latest && !error && <p className="muted">The review reads the numbers, checks, taste target and every tasting of this version, and suggests up to five changes for the next one.</p>}
      {latest && (
        <div className="ai-review">
          <p>{latest.review.summary}</p>
          {latest.review.suggestions.length > 0 && <>
            <h3>Try next time</h3>
            <ol className="suggestions">
              {latest.review.suggestions.map((s, index) => (
                <li key={index}>
                  <strong>{s.change}</strong> <span className={`confidence ${s.confidence}`}>{s.confidence} confidence</span>
                  <div className="muted">{s.area} · {s.why}</div>
                </li>
              ))}
            </ol>
          </>}
          {latest.review.strengths.length > 0 && <><h3>Working well</h3><ul>{latest.review.strengths.map((s) => <li key={s}>{s}</li>)}</ul></>}
          {latest.review.watch_for.length > 0 && <><h3>Watch for on the next batch</h3><ul>{latest.review.watch_for.map((s) => <li key={s}>{s}</li>)}</ul></>}
          <p className="muted small">{new Date(latest.created_at).toLocaleString()} · {latest.model}{reviews.length > 1 ? ` · ${reviews.length - 1} earlier review${reviews.length > 2 ? "s" : ""}` : ""}</p>
        </div>
      )}
    </section>
  );
}
