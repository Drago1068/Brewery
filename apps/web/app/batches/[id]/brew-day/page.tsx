"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { apiFetch } from "@/lib/api";
import {
  ENTRY_LABELS,
  PHASES,
  additionCountdowns,
  alarms,
  applyChange,
  cToF,
  entryText,
  formatClock,
  formatItem,
  gallons,
  mergeChanges,
  parseEntry,
  secondsLeft,
  type BrewDay,
  type BrewDayChange,
  type EntryKey,
  type Progress,
  type Step,
} from "@/lib/brewday";
import { CancelBrew } from "@/app/components/cancel-brew";
import { loadGravityUnit, type GravityUnit } from "@/lib/gravity";

import { PlannedVsActualCard } from "../planned-vs-actual";
import { StockCard } from "./stock-card";
import { InfoTip } from "@/app/components/info-tip";

const pendingKey = (id: string) => `brewing.brewDay.pending.${id}`;

function localDate() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/** Short beep plus vibration; the audio context is unlocked by the brewer's first tap. */
function useAlarmSound() {
  const context = useRef<AudioContext | null>(null);
  const unlock = useCallback(() => {
    if (!context.current && typeof window !== "undefined" && "AudioContext" in window) context.current = new AudioContext();
    void context.current?.resume();
  }, []);
  const ring = useCallback(() => {
    navigator.vibrate?.([400, 200, 400, 200, 400]);
    const audio = context.current;
    if (!audio) return;
    for (const offset of [0, 0.5, 1]) {
      const tone = audio.createOscillator();
      const gain = audio.createGain();
      tone.frequency.value = 880;
      gain.gain.value = 0.3;
      tone.connect(gain).connect(audio.destination);
      tone.start(audio.currentTime + offset);
      tone.stop(audio.currentTime + offset + 0.3);
    }
  }, []);
  return { unlock, ring };
}

/** Keep the phone screen on while a timer runs (re-requested when the page is shown again). */
function useWakeLock(active: boolean) {
  useEffect(() => {
    if (!active || !("wakeLock" in navigator)) return;
    let lock: WakeLockSentinel | null = null;
    const request = () => {
      if (document.visibilityState === "visible") navigator.wakeLock.request("screen").then((l) => (lock = l)).catch(() => undefined);
    };
    request();
    document.addEventListener("visibilitychange", request);
    return () => {
      document.removeEventListener("visibilitychange", request);
      void lock?.release();
    };
  }, [active]);
}

export default function BrewDayPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [data, setData] = useState<BrewDay>();
  const [progress, setProgress] = useState<Progress>({ done: {}, timers: {}, entries: {} });
  const [texts, setTexts] = useState<Partial<Record<EntryKey, string>>>({});
  const [entryErrors, setEntryErrors] = useState<Partial<Record<EntryKey, string>>>({});
  const [error, setError] = useState("");
  const [unsaved, setUnsaved] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [gravityUnit] = useState<GravityUnit>(() => loadGravityUnit(typeof window === "undefined" ? undefined : window.localStorage));
  const sending = useRef(false);
  const rung = useRef(new Set<string>());
  const { unlock, ring } = useAlarmSound();

  // Changes not yet saved live in localStorage, so a dropped connection or reload loses nothing.
  const readPending = useCallback((): BrewDayChange | null => {
    const raw = window.localStorage.getItem(pendingKey(id));
    return raw ? (JSON.parse(raw) as BrewDayChange) : null;
  }, [id]);

  const flush = useCallback(async () => {
    if (sending.current) return;
    sending.current = true;
    try {
      // Keep sending until nothing is waiting: a tap made while a save is in flight goes next.
      for (let pending = readPending(); pending; ) {
        const saved = await apiFetch<BrewDay>(`/lab/batches/${id}/brew-day`, { method: "PATCH", body: JSON.stringify({ ...pending, today: localDate() }) });
        const after = readPending();
        const newer = after && JSON.stringify(after) !== JSON.stringify(pending) ? after : null;
        if (newer) window.localStorage.setItem(pendingKey(id), JSON.stringify(newer));
        else window.localStorage.removeItem(pendingKey(id));
        setData(saved);
        setProgress(newer ? applyChange(saved.progress, newer) : saved.progress);
        setUnsaved(Boolean(newer));
        pending = newer;
      }
    } catch (cause) {
      setUnsaved(true);
      const status = (cause as { status?: number }).status;
      if (status === 400 || status === 404 || status === 422) {
        // The server refused it: drop the change rather than retry it forever.
        window.localStorage.removeItem(pendingKey(id));
        setError((cause as Error).message);
        setUnsaved(false);
        apiFetch<BrewDay>(`/lab/batches/${id}/brew-day`).then((fresh) => setProgress(fresh.progress)).catch(() => undefined);
      } else if (status === 401) {
        setError("Signed out. Sign in again; your changes are kept on this phone.");
      }
    } finally {
      sending.current = false;
    }
  }, [id, readPending]);

  useEffect(() => {
    apiFetch<BrewDay>(`/lab/batches/${id}/brew-day`)
      .then((loaded) => {
        const pending = readPending();
        const merged = pending ? applyChange(loaded.progress, pending) : loaded.progress;
        setData(loaded);
        setProgress(merged);
        setTexts(Object.fromEntries(Object.entries(merged.entries).map(([key, value]) => [key, entryText(key as EntryKey, value, gravityUnit)])));
        if (pending) {
          setUnsaved(true);
          void flush();
        }
      })
      .catch((cause: Error) => setError(cause.message));
  }, [id, gravityUnit, readPending, flush]);

  useEffect(() => {
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    const retry = window.setInterval(() => void flush(), 15_000);
    return () => {
      window.clearInterval(tick);
      window.clearInterval(retry);
    };
  }, [flush]);

  function change(delta: BrewDayChange) {
    unlock();
    setError("");
    const pending = readPending();
    window.localStorage.setItem(pendingKey(id), JSON.stringify(pending ? mergeChanges(pending, delta) : delta));
    setProgress((current) => applyChange(current, delta));
    setUnsaved(true);
    void flush();
  }

  function toggle(step: Step) {
    change({ done: { [step.key]: progress.done[step.key] ? null : new Date().toISOString() } });
  }

  function saveEntry(key: EntryKey) {
    try {
      const value = parseEntry(key, texts[key] ?? "", gravityUnit);
      setEntryErrors((current) => ({ ...current, [key]: undefined }));
      if ((progress.entries[key] ?? null) !== value) change({ entries: { [key]: value } });
    } catch (cause) {
      setEntryErrors((current) => ({ ...current, [key]: (cause as Error).message }));
    }
  }

  const steps = useMemo(() => data?.steps ?? [], [data]);
  const ringing = useMemo(() => alarms(steps, progress, now), [steps, progress, now]);
  const ringingKey = ringing.join(",");
  useEffect(() => {
    const fresh = ringingKey.split(",").filter((key) => key && !rung.current.has(key));
    if (fresh.length) ring();
    fresh.forEach((key) => rung.current.add(key));
  }, [ringingKey, ring]);

  const running = steps.filter((s) => s.timer_minutes && progress.timers[s.key] && !progress.done[s.key]);
  useWakeLock(running.length > 0);

  if (error && !data) return <div className="page-shell recipe-page"><div className="alert error" role="alert">{error}</div><Link href={`/batches/${id}`}>Back to the batch</Link></div>;
  if (!data) return <div className="page-shell recipe-page"><p>Loading brew day…</p></div>;

  const countdowns = additionCountdowns(steps, progress, now);
  const upcoming = Object.entries(countdowns)
    .filter(([key, left]) => left > 0 && !progress.done[key])
    .sort((a, b) => a[1] - b[1])[0];
  const stepByKey = Object.fromEntries(steps.map((s) => [s.key, s]));
  const doneCount = steps.filter((s) => progress.done[s.key]).length;

  function details(step: Step) {
    const parts: string[] = [];
    if (step.volume_liters) parts.push(gallons(step.volume_liters));
    if (step.temperature_c) parts.push(`${Math.round(cToF(step.temperature_c))}°F`);
    if (step.timer_minutes) parts.push(`${step.timer_minutes} min`);
    if (step.planned_volume_liters) parts.push(`aim for ${gallons(step.planned_volume_liters)}`);
    if (step.key.startsWith("boil-add")) parts.push(step.boil_minute === null || step.boil_minute === undefined ? "no time in the recipe" : step.boil_minute === 0 ? "at flameout" : `${step.boil_minute} min left in the boil`);
    if (step.key === "mash-rest-0" && data?.planned.mash_ph) parts.push(`pH ${Number(data.planned.mash_ph).toFixed(2)}`);
    return parts.join(" · ");
  }

  return (
    <div className="page-shell recipe-page brew-day-page">
      <section className="hero compact-hero">
        <div>
          <div className="eyebrow"><Link href={`/batches/${id}`}>{data.recipe_name} · v{data.version_number} · {data.label}</Link></div>
          <h1>Brew day <InfoTip topic="brewDay" label="brew day" /></h1>
          <p className="lede">{doneCount} of {steps.length} steps done{unsaved ? " · saving…" : ""}</p>
          <CancelBrew
            what="Removes this batch with its brew-day progress and Tilt readings. The recipe is not touched."
            onConfirm={async (reason) => {
              await apiFetch(`/lab/batches/${id}?reason=${encodeURIComponent(reason)}`, { method: "DELETE" });
              router.push("/brews");
            }}
          />
        </div>
      </section>

      {(running.length > 0 || upcoming || ringing.length > 0) && (
        <div className="bd-now" aria-live="polite">
          {running.map((s) => {
            const left = secondsLeft(progress.timers[s.key], s.timer_minutes!, now);
            return <div key={s.key} className={left <= 0 ? "alarm" : ""}><span>{s.is_boil ? "Boil" : s.title}</span><strong>{left > 0 ? formatClock(left) : `Done ${formatClock(left)}`}</strong></div>;
          })}
          {ringing.filter((key) => stepByKey[key]?.phase === "boil" && !stepByKey[key].is_boil).map((key) => (
            <div key={key} className="alarm"><span>Add now</span><strong>{stepByKey[key].title.replace(/^Add /, "")}</strong></div>
          ))}
          {upcoming && <div><span>Next: {stepByKey[upcoming[0]].title.replace(/^Add /, "")}</span><strong>{formatClock(upcoming[1])}</strong></div>}
        </div>
      )}
      {running.length > 0 && (
        <p className="bd-alarm-link">
          <a className="button-link" href={`/api/v1/lab/batches/${id}/brew-day/alarms.ics`}>Put alarms on my phone</a>
          <small className="muted">Adds a calendar alert for each addition and timer, so the phone sounds them when it&apos;s locked. Tap again if you restart a timer.</small>
        </p>
      )}
      {error && <div className="alert error" role="alert">{error}</div>}
      {unsaved && <p className="muted small">Not saved yet. Changes are kept on this phone and sent when the connection is back.</p>}

      <StockCard batchId={id} />

      {PHASES.filter((phase) => steps.some((s) => s.phase === phase.key)).map((phase) => (
        <section key={phase.key} className="card bd-phase" aria-labelledby={`phase-${phase.key}`}>
          <h2 id={`phase-${phase.key}`}>{phase.label}</h2>
          <ol className="bd-steps">
            {steps.filter((s) => s.phase === phase.key).map((step) => {
              const done = Boolean(progress.done[step.key]);
              const started = progress.timers[step.key];
              const left = started && step.timer_minutes ? secondsLeft(started, step.timer_minutes, now) : null;
              const due = countdowns[step.key];
              return (
                <li key={step.key} className={`bd-step${done ? " done" : ""}${ringing.includes(step.key) ? " alarm" : ""}`}>
                  <button type="button" className="bd-tick" aria-pressed={done} aria-label={`${done ? "Untick" : "Tick"} ${step.title}`} onClick={() => toggle(step)}>{done ? "✓" : ""}</button>
                  <div className="bd-body">
                    <strong>{step.title}</strong>
                    {details(step) && <small>{details(step)}</small>}
                    {step.items && step.items.length > 0 && step.key.startsWith("boil-add") === false && (
                      <ul className="bd-items">{step.items.map((item, index) => <li key={index}>{formatItem(item)}</li>)}</ul>
                    )}
                    {step.key.startsWith("boil-add") && step.items?.[0] && <small>{formatItem(step.items[0])}{due !== undefined && !done ? (due > 0 ? ` · in ${formatClock(due)}` : " · add now") : ""}</small>}
                    {step.timer_minutes && !done ? (
                      <div className="bd-timer">
                        {left === null ? (
                          <button type="button" className="primary" onClick={() => change({ timers: { [step.key]: new Date().toISOString() } })}>
                            {step.is_boil ? `Boil started: start ${step.timer_minutes} min timer` : `Start ${step.timer_minutes} min timer`}
                          </button>
                        ) : (
                          <>
                            <strong className={left <= 0 ? "over" : ""}>{left > 0 ? `${formatClock(left)} left` : `Time's up ${formatClock(left)}`}</strong>
                            <button type="button" className="secondary dark" onClick={() => change({ timers: { [step.key]: null } })}>Reset</button>
                          </>
                        )}
                      </div>
                    ) : null}
                    {step.measure && step.measure.length > 0 && (
                      <div className="bd-entries">
                        {step.measure.map((key) => (
                          <label key={key}>
                            {key === "og" || key === "preboil_gravity" ? `${ENTRY_LABELS[key]} (${gravityUnit === "plato" ? "°P" : "SG"})` : ENTRY_LABELS[key]}
                            <input
                              inputMode="decimal"
                              value={texts[key] ?? ""}
                              onChange={(event) => setTexts((current) => ({ ...current, [key]: event.target.value }))}
                              onBlur={() => saveEntry(key)}
                              onKeyDown={(event) => { if (event.key === "Enter") (event.target as HTMLInputElement).blur(); }}
                            />
                            {entryErrors[key] && <span className="field-error" role="alert">{entryErrors[key]}</span>}
                          </label>
                        ))}
                      </div>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      ))}

      <PlannedVsActualCard data={data.planned_vs_actual} gravityUnit={gravityUnit} />
    </div>
  );
}
