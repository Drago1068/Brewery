"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import {
  clock,
  inputUnit,
  nextStep,
  secondsLeft,
  secondsUntilAddition,
  showReading,
  toApiValue,
  type BrewChecklist,
  type BrewStep,
} from "@/lib/brewday";
import { loadGravityUnit, type GravityUnit } from "@/lib/gravity";

type WakeLock = { release: () => Promise<void> };

export default function BrewDayPage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<BrewChecklist>();
  const [error, setError] = useState("");
  const [busyKey, setBusyKey] = useState("");
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [now, setNow] = useState(() => Date.now());
  const [gravity] = useState<GravityUnit>(() =>
    loadGravityUnit(typeof window === "undefined" ? undefined : window.localStorage),
  );

  const load = useCallback(() => {
    apiFetch<BrewChecklist>(`/lab/batches/${id}/brew-day`)
      .then((loaded) => {
        setData(loaded);
        // Open at the step to do next.
        const next = nextStep(loaded.steps);
        if (next) window.setTimeout(() => document.getElementById(`step-${next.key}`)?.scrollIntoView({ block: "center" }), 50);
      })
      .catch((cause: Error) => setError(cause.message));
  }, [id]);

  useEffect(() => {
    const first = window.setTimeout(load, 0);
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(tick);
    };
  }, [load]);

  // Keep the phone screen on while the checklist is open.
  useEffect(() => {
    let lock: WakeLock | null = null;
    const nav = navigator as Navigator & { wakeLock?: { request: (type: "screen") => Promise<WakeLock> } };
    const grab = () => {
      if (document.visibilityState === "visible") nav.wakeLock?.request("screen").then((l) => { lock = l; }).catch(() => {});
    };
    grab();
    document.addEventListener("visibilitychange", grab);
    return () => {
      document.removeEventListener("visibilitychange", grab);
      lock?.release().catch(() => {});
    };
  }, []);

  async function act(step: BrewStep, action: "start" | "done" | "undo" | "record", value?: string) {
    setBusyKey(step.key);
    setError("");
    try {
      const updated = await apiFetch<BrewChecklist>(`/lab/batches/${id}/brew-day/${step.key}`, {
        method: "PUT",
        body: JSON.stringify({ action, value }),
      });
      setData(updated);
      if (action === "record") setDrafts((d) => ({ ...d, [step.key]: "" }));
    } catch (cause) {
      setError(cause instanceof ApiError || cause instanceof Error ? cause.message : "Could not save.");
    } finally {
      setBusyKey("");
    }
  }

  function record(step: BrewStep) {
    if (!step.reading) return;
    try {
      act(step, "record", toApiValue(drafts[step.key] ?? "", step.reading, gravity));
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  if (!data) {
    return (
      <div className="page-shell recipe-page">
        {error ? <div className="alert error" role="alert">{error}</div> : <p>Loading brew day…</p>}
      </div>
    );
  }

  const boil = data.steps.find((s) => s.key === "boil");
  const next = nextStep(data.steps);
  const doneCount = data.steps.filter((s) => s.done_at).length;
  const sections = Array.from(new Set(data.steps.map((s) => s.section)));
  const running = data.steps
    .map((s) => ({ step: s, left: secondsLeft(s, now) }))
    .filter((t): t is { step: BrewStep; left: number } => t.left !== null);
  const upcoming = data.steps
    .filter((s) => !s.done_at)
    .map((s) => ({ step: s, until: secondsUntilAddition(s, boil, now) }))
    .filter((t): t is { step: BrewStep; until: number } => t.until !== null)[0];

  return (
    <div className="page-shell recipe-page brew-day-page">
      <section className="brew-day-head">
        <div>
          <div className="eyebrow"><Link href={`/batches/${id}`}>{data.label}</Link></div>
          <h1>Brew day</h1>
          <p className="muted">{doneCount} of {data.steps.length} steps done{next ? ` · Next: ${next.title}` : " · All done"}</p>
        </div>
      </section>

      {error && <div className="alert error" role="alert">{error}</div>}

      {(running.length > 0 || upcoming) && (
        <div className="brew-timer-bar" aria-live="polite">
          {running.map(({ step, left }) => (
            <a key={step.key} href={`#step-${step.key}`} className={left <= 0 ? "over" : ""}>
              {step.title}: <strong>{left <= 0 ? "time's up" : clock(left)}</strong>
            </a>
          ))}
          {upcoming && (
            <a href={`#step-${upcoming.step.key}`} className={upcoming.until <= 0 ? "over" : ""}>
              {upcoming.step.items.join(", ") || upcoming.step.title}: <strong>{upcoming.until <= 0 ? "add now" : `in ${clock(upcoming.until)}`}</strong>
            </a>
          )}
        </div>
      )}

      {sections.map((section) => (
        <section key={section} className="card brew-section" aria-label={section}>
          <h2>{section === "Fermenter" ? "Into the fermenter" : section}</h2>
          <ol className="brew-steps">
            {data.steps.filter((s) => s.section === section).map((step) => {
              const left = secondsLeft(step, now);
              const until = secondsUntilAddition(step, boil, now);
              const due = until !== null && until <= 0 && !step.done_at;
              const isNext = next?.key === step.key;
              const busy = busyKey === step.key;
              return (
                <li key={step.key} id={`step-${step.key}`} className={`brew-step${step.done_at ? " done" : ""}${isNext ? " next" : ""}${due ? " due" : ""}`}>
                  <div className="brew-step-head">
                    <strong>{step.title}</strong>
                    {left !== null && <span className={`brew-clock${left <= 0 ? " over" : ""}`} aria-live="polite">{left <= 0 ? "Time's up" : clock(left)}</span>}
                    {until !== null && !step.done_at && <span className={`brew-clock${due ? " over" : ""}`}>{due ? "Add now" : `in ${clock(until)}`}</span>}
                  </div>
                  {step.detail && !step.done_at && <p className="muted">{step.detail}</p>}
                  {step.items.length > 0 && !step.done_at && <ul className="brew-items">{step.items.map((item) => <li key={item}>{item}</li>)}</ul>}

                  {step.reading && step.done_at ? (
                    <div className="brew-done-row">
                      <span>Recorded <strong>{showReading(step.reading.value, step.reading.unit, gravity)}</strong> · planned {showReading(step.reading.planned, step.reading.unit, gravity)}</span>
                      <button className="link-button" disabled={busy} onClick={() => act(step, "undo")}>Change</button>
                    </div>
                  ) : step.reading ? (
                    <div className="brew-reading">
                      <div className="muted">
                        Planned {showReading(step.reading.planned, step.reading.unit, gravity)}
                        {step.reading.value !== null && <> · Recorded <strong>{showReading(step.reading.value, step.reading.unit, gravity)}</strong></>}
                      </div>
                      <div className="brew-reading-input">
                        <input
                          inputMode="decimal"
                          aria-label={`${step.reading.label} in ${inputUnit(step.reading, gravity)}`}
                          placeholder={inputUnit(step.reading, gravity)}
                          value={drafts[step.key] ?? ""}
                          onChange={(e) => setDrafts((d) => ({ ...d, [step.key]: e.target.value }))}
                          onKeyDown={(e) => { if (e.key === "Enter") record(step); }}
                        />
                        <button className="primary" disabled={busy} onClick={() => record(step)}>Save</button>
                      </div>
                    </div>
                  ) : (
                    <div className="button-row">
                      {step.done_at ? (
                        <button className="link-button" disabled={busy} onClick={() => act(step, "undo")}>Undo</button>
                      ) : step.minutes && !step.started_at ? (
                        <>
                          <button className="primary" disabled={busy} onClick={() => act(step, "start")}>Start {step.minutes} min</button>
                          <button className="secondary dark" disabled={busy} onClick={() => act(step, "done")}>Done</button>
                        </>
                      ) : (
                        <button className="primary" disabled={busy} onClick={() => act(step, "done")}>Done</button>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ol>
        </section>
      ))}
    </div>
  );
}
