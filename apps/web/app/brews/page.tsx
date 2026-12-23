"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import type { FermentationSessionSummary } from "@/lib/fermentation";
import { formatGravity, loadGravityUnit } from "@/lib/gravity";
import { isActive, measuredResults, type ListedBatch } from "@/lib/lab";
import { formatVolume } from "@/lib/recipe";
import { clientStorage, loadUnits } from "@/lib/settings";
import { InfoTip } from "@/app/components/info-tip";

export default function Brews() {
  const router = useRouter();
  const [batches, setBatches] = useState<ListedBatch[]>();
  const [activeBrewId, setActiveBrewId] = useState<string>();
  const [fermentationId, setFermentationId] = useState<string>();
  const [error, setError] = useState("");
  const [gravity] = useState(() => loadGravityUnit(clientStorage()));
  const [units] = useState(() => loadUnits(clientStorage()));

  useEffect(() => {
    Promise.all([
      apiFetch<ListedBatch[]>("/lab/batches"),
      apiFetch<{ id: string } | null>("/brew-sessions/active"),
      apiFetch<FermentationSessionSummary[]>("/fermentation-sessions"),
    ])
      .then(([items, active, fermentations]) => {
        setBatches(items);
        setActiveBrewId(active?.id);
        setFermentationId(fermentations.find((item) => item.status !== "CLOSED" && item.status !== "ABORTED")?.id);
      })
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load your brews.");
      });
  }, [router]);

  if (!batches) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading brews…</p>}</div>;
  const active = batches.filter(isActive);
  const done = batches.length - active.length;

  return (
    <div className="page-shell compact-page">
      <div className="list-head">
        <h1>Active Brews <InfoTip topic="activeBrews" label="active brews" /> <span className="muted">{active.length}</span></h1>
        <Link className="tool-button primary-tool" href="/">Brew a recipe</Link>
      </div>
      {activeBrewId && (
        <section className="active-banner">
          <div><span className="pulse" /> Guided brew session in progress</div>
          <button className="secondary" onClick={() => router.push(`/brew/${activeBrewId}`)}>Resume brew</button>
        </section>
      )}
      {fermentationId && (
        <section className="active-banner">
          <div><span className="pulse" /> Fermentation worksheet open</div>
          <button className="secondary" onClick={() => router.push(`/ferment/${fermentationId}`)}>Resume fermentation</button>
        </section>
      )}
      <div className="recipe-table brew-table" role="table" aria-label="Batches">
        {active.length === 0 && (
          <div className="empty-row">No active batches. Open a recipe, go to its Batches tab and log a batch to start brew day.</div>
        )}
        {active.map((batch) => {
          const result = measuredResults(batch.og, batch.fg);
          return (
            <div className="brew-row" role="row" key={batch.id}>
              <Link className="brew-main" href={`/batches/${batch.id}`}>
                <strong>{batch.label}</strong>
                <span className="muted">{batch.recipe_name ?? "Recipe"}{batch.version_number ? ` v${batch.version_number}` : ""}</span>
              </Link>
              <span className="num">{batch.brew_date ?? "No date"}</span>
              <span className="num">OG {formatGravity(batch.og, gravity)}{batch.fg ? ` · FG ${formatGravity(batch.fg, gravity)}` : ""}</span>
              <span className="num">{result ? `${result.abv.toFixed(1)}% ABV` : batch.fermenter_volume_liters ? formatVolume(batch.fermenter_volume_liters, units) : ""}</span>
              <Link className="tool-button" href={`/batches/${batch.id}/brew-day`}>Brew day</Link>
            </div>
          );
        })}
      </div>
      {done > 0 && (
        <p className="muted">
          Packaged batches move to <Link href="/batches">Batches</Link> ({done}), where you rate and review them.
        </p>
      )}
    </div>
  );
}
