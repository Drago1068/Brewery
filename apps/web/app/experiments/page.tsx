"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { ApiError, apiFetch } from "@/lib/api";
import { DECISION_LABEL, STATUS_LABEL, blindText, nextStep, type ListedExperiment } from "@/lib/experiments";

/** Every planned experiment: the open ones with what to do next, then the finished ones. */
export default function Experiments() {
  const router = useRouter();
  const [items, setItems] = useState<ListedExperiment[]>();
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<ListedExperiment[]>("/lab/experiments")
      .then(setItems)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load the experiments.");
      });
  }, [router]);

  const open = items?.filter((item) => !item.decision) ?? [];
  const done = items?.filter((item) => item.decision) ?? [];
  const row = (item: ListedExperiment) => (
    <Link key={item.id} role="listitem" href={`/experiments/${item.id}`} className="exp-row">
      <strong>{item.change.text}</strong>
      <span className="muted">{item.recipe_name} · v{item.control.version_number}{item.variant.version_id === item.control.version_id ? "" : ` and v${item.variant.version_number}`} · {item.design === "split" ? "split brew" : "two brew days"}</span>
      <span className="exp-next">{item.decision ? item.conclusion || blindText(item.blind) : nextStep(item).text}</span>
      <span className={`qa-result ${item.status === "tasting" ? "ok" : ""}`}>{item.decision ? DECISION_LABEL[item.decision] : STATUS_LABEL[item.status]}</span>
    </Link>
  );

  return (
    <div className="page-shell compact-page">
      <div className="list-head">
        <h1>Experiments <InfoTip topic="experiments" label="experiments" /> {items && <span className="muted">{items.length}</span>}</h1>
        <div className="qa-start">
          <Link className="tool-button primary-tool" href="/experiments/new">Plan an experiment</Link>
          <Link className="tool-button" href="/batches">Batches</Link>
        </div>
      </div>
      {error && <div className="alert error" role="alert">{error}</div>}
      {!items && !error && <p className="muted">Loading experiments…</p>}
      {items && items.length === 0 && (
        <section className="card">
          <p>Pick a recipe and change one thing, such as the dry hop, the yeast or the mash temperature. The app sets up both batches and helps you taste them blind, so you find out if the change is worth it.</p>
          <Link className="tool-button primary-tool" href="/experiments/new">Plan your first experiment</Link>
        </section>
      )}
      {open.length > 0 && <div className="qa-list" role="list" aria-label="Open experiments">{open.map(row)}</div>}
      {done.length > 0 && <><h2 className="exp-group">Finished</h2><div className="qa-list" role="list" aria-label="Finished experiments">{done.map(row)}</div></>}
    </div>
  );
}
