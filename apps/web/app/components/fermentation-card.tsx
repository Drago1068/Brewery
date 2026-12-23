"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { Units } from "@/lib/brewday";
import { fermenterName, finishText, STATUS, type FermentDetail } from "@/lib/fermenting";
import { formatGravity } from "@/lib/gravity";
import { formatTemp } from "@/lib/process";
import { InfoTip } from "@/app/components/info-tip";

/** Where the fermentation stands, for the batch and brew-day pages. The log, the chart and
 * the Tilt set-up live on the Fermentation screen only. */
export function FermentationCard({ batchId, units, version }: { batchId: string; units: Pick<Units, "gravity" | "temps">; version?: string }) {
  const [detail, setDetail] = useState<FermentDetail>();
  const [error, setError] = useState("");
  const [now] = useState(() => Date.now());

  useEffect(() => {
    apiFetch<FermentDetail>(`/lab/batches/${batchId}/fermentation`).then(setDetail).catch((cause: Error) => setError(cause.message));
  }, [batchId, version]);

  const started = detail && detail.stage !== "brewing" && (detail.readings.length > 0 || detail.stage === "fermenting");
  return (
    <section className="card compact-card" aria-labelledby="ferment-card">
      <div className="section-heading">
        <h2 id="ferment-card">Fermentation <InfoTip topic="fermentationMenu" label="fermentation" /></h2>
        <Link className="tool-button" href={`/fermentation/${batchId}`}>Open log</Link>
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
      {detail && !started && <p className="muted">No readings yet. Open the log to set the fermenter number, connect a Tilt or add readings by hand.</p>}
      {detail && started && (
        <p>
          <strong className={`ferment-status ${STATUS[detail.status].tone}`}>{detail.stage === "packaged" ? "Packaged" : STATUS[detail.status].label}</strong>{" "}
          {fermenterName(detail.fermenter)} · {formatGravity(detail.gravity, units.gravity).replace("Not calculated", "No gravity yet")}
          {detail.temperature_c ? ` · ${formatTemp(detail.temperature_c, units.temps, 1)}` : ""}
          {detail.stage === "fermenting" ? ` · ${finishText(detail, now)}` : ""}
        </p>
      )}
    </section>
  );
}
