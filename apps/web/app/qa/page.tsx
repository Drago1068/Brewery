"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { QaResultBadge } from "@/app/components/qa-result";
import { ApiError, apiFetch } from "@/lib/api";
import { KIND_LABEL, type QaPanelListed } from "@/lib/qa";

/** Every QA panel, newest first. */
export default function QaPanels() {
  const router = useRouter();
  const [panels, setPanels] = useState<QaPanelListed[]>();
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<QaPanelListed[]>("/lab/qa-panels")
      .then(setPanels)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load the QA panels.");
      });
  }, [router]);

  return (
    <div className="page-shell compact-page">
      <div className="list-head">
        <h1>QA panels <InfoTip topic="qaPanels" label="QA panels" /> {panels && <span className="muted">{panels.length}</span>}</h1>
        <Link className="tool-button" href="/batches">Batches</Link>
      </div>
      {error && <div className="alert error" role="alert">{error}</div>}
      {!panels && !error && <p className="muted">Loading panels…</p>}
      {panels && (
        <div className="qa-list" role="list">
          {panels.length === 0 && <div className="empty-row">No panels yet. Open a batch and start a true-to-brand panel or a triangle test.</div>}
          {panels.map((panel) => (
            <Link key={panel.id} role="listitem" href={`/qa/${panel.id}`} className="qa-row">
              <strong>{panel.title}</strong>
              <span className="muted">{KIND_LABEL[panel.kind]} · {panel.held_on} · {panel.summary.responses} tasters{panel.status === "closed" ? " · closed" : ""}</span>
              <QaResultBadge kind={panel.kind} summary={panel.summary} />
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
