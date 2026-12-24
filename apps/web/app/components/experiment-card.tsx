"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { InfoTip } from "@/app/components/info-tip";
import { apiFetch } from "@/lib/api";
import { DECISION_LABEL, STATUS_LABEL, type ListedExperiment } from "@/lib/experiments";

/** On a batch page: the experiments this batch is part of. */
export function ExperimentCard({ batchId }: { batchId: string }) {
  const [experiments, setExperiments] = useState<ListedExperiment[]>([]);

  useEffect(() => {
    apiFetch<ListedExperiment[]>(`/lab/experiments?batch_id=${batchId}`).then(setExperiments).catch(() => undefined);
  }, [batchId]);

  if (experiments.length === 0) return null;
  return (
    <section className="card" aria-labelledby="experiment-heading">
      <div className="section-heading"><h2 id="experiment-heading">Experiment <InfoTip topic="experiments" label="experiments" /></h2></div>
      <div className="qa-list">
        {experiments.map((item) => (
          <Link key={item.id} href={`/experiments/${item.id}`} className="qa-row">
            <strong>{item.title}</strong>
            <span className="muted">This is {item.control.batch?.id === batchId ? "A, the original" : "B, the changed beer"}</span>
            <span className="qa-result">{item.decision ? DECISION_LABEL[item.decision] : STATUS_LABEL[item.status]}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
