"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { formatGravity, loadGravityUnit } from "@/lib/gravity";
import { PACKAGING, completedBatches, measuredResults, stars, type BatchSort, type ListedBatch } from "@/lib/lab";
import { clientStorage } from "@/lib/settings";
import { InfoTip } from "@/app/components/info-tip";

/** Completed (packaged) batches with rating, scores and review, like Brewfather's "Completed" list. */
export default function Batches() {
  const router = useRouter();
  const [batches, setBatches] = useState<ListedBatch[]>();
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<BatchSort>("packaged");
  const [gravity] = useState(() => loadGravityUnit(clientStorage()));

  useEffect(() => {
    apiFetch<ListedBatch[]>("/lab/batches")
      .then(setBatches)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load your batches.");
      });
  }, [router]);

  if (!batches) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading batches…</p>}</div>;
  const all = completedBatches(batches, "", "packaged");
  const shown = completedBatches(batches, query, sort);

  return (
    <div className="page-shell compact-page">
      <div className="list-head">
        <h1>Batches <InfoTip topic="batchList" label="batches" /> <span className="muted">{shown.length === all.length ? all.length : `${shown.length} of ${all.length}`}</span></h1>
        <div className="qa-start"><Link className="tool-button" href="/experiments">Experiments</Link><Link className="tool-button" href="/qa">QA panels</Link><Link className="tool-button" href="/brews">Active brews</Link></div>
      </div>
      <div className="list-filters">
        <input type="search" aria-label="Search batches" placeholder="Search recipe, batch or review" value={query} onChange={(event) => setQuery(event.target.value)} />
        <select aria-label="Sort" value={sort} onChange={(event) => setSort(event.target.value as BatchSort)}>
          <option value="packaged">Newest packaged</option>
          <option value="rating">Best rated</option>
          <option value="score">Best score</option>
          <option value="name">Recipe A–Z</option>
        </select>
      </div>
      <div className="batch-list" role="list" aria-label="Completed batches">
        {shown.length === 0 && (
          <div className="empty-row">
            {all.length ? "No batch matches." : "No completed batches yet. Open an active brew and use Package & review when it is kegged or bottled."}
          </div>
        )}
        {shown.map((batch) => {
          const result = measuredResults(batch.og, batch.fg);
          const packaging = PACKAGING.find((item) => item.key === batch.packaging)?.label;
          return (
            <Link className="batch-card" role="listitem" key={batch.id} href={`/batches/${batch.id}`}>
              <div className="batch-card-head">
                <div className="brew-main">
                  <strong>{batch.recipe_name ?? "Recipe"}{batch.version_number ? <small> v{batch.version_number}</small> : null}</strong>
                  <span className="muted">{batch.label}</span>
                </div>
                <span className="stars" aria-label={batch.rating ? `${batch.rating} of 5 stars` : "Not rated"}>{batch.rating ? stars(batch.rating) : <em className="muted">Not rated</em>}</span>
              </div>
              <div className="batch-facts">
                <span>Packaged {batch.packaged_on}{packaging ? ` · ${packaging}` : ""}</span>
                {batch.brew_date && <span>Brewed {batch.brew_date}</span>}
                {batch.og && <span>OG {formatGravity(batch.og, gravity)}{batch.fg ? ` · FG ${formatGravity(batch.fg, gravity)}` : ""}</span>}
                {result && <span>{result.abv.toFixed(1)}% ABV</span>}
                {batch.tasting_count ? (
                  <span>{batch.tasting_count} tasting{batch.tasting_count > 1 ? "s" : ""}{batch.best_score != null ? ` · best ${batch.best_score}/50` : ""}{batch.average_score != null && batch.tasting_count > 1 ? ` · avg ${batch.average_score}` : ""}</span>
                ) : <span className="muted">No tastings yet</span>}
              </div>
              {batch.awards && batch.awards.length > 0 && <div className="awards">🏅 {batch.awards.join(" · ")}</div>}
              {batch.review && <p className="review-snippet">{batch.review}</p>}
            </Link>
          );
        })}
      </div>
    </div>
  );
}
