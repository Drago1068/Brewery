"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { apiFetch } from "@/lib/api";
import {
  NO_PROGRESS,
  additionCountdowns,
  alarms,
  applyChange,
  currentTab,
  extraSteps,
  formatClock,
  formatItem,
  mergeChanges,
  newKey,
  pauseTimer,
  readingsFor,
  resumeTimer,
  stepTab,
  timerLeft,
  type BrewDay,
  type BrewDayChange,
  type EntryKey,
  type Progress,
  type Step,
  type Tab,
  type Units,
} from "@/lib/brewday";
import { guide, type Guide, type GuideContext, type GuideKey } from "@/lib/brewGuide";
import { formatGravity, loadGravityUnit, saveGravityUnit } from "@/lib/gravity";
import { formatTemp } from "@/lib/process";
import { formatVolume, type RecipeDesign } from "@/lib/recipe";
import { clientStorage, loadTempUnit, loadUnits, saveTempUnit } from "@/lib/settings";
import { FermentationCard } from "@/app/components/fermentation-card";
import { CancelBrew } from "@/app/components/cancel-brew";
import { InfoTip } from "@/app/components/info-tip";
import { LearnCard } from "@/app/components/learn-card";
import { FermentTab, WaterTab, YeastTab } from "@/app/recipes/[id]/process-tabs";

import { PlannedVsActualCard } from "../planned-vs-actual";
import { Entries, StepRow, TimersPanel, type DayProps } from "./parts";
import { StockCard } from "./stock-card";

const TABS: [Tab, string][] = [
  ["design", "Design"],
  ["starter", "Starter"],
  ["water", "Water"],
  ["mash", "Mash"],
  ["boil", "Boil"],
  ["ferment", "Ferment"],
  ["timer", "Timer"],
  ["results", "Results"],
];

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

/** Wide screens keep the timers beside the tabs, so the Timer tab is only for phones. */
function useWide(query = "(min-width: 1000px)") {
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const media = window.matchMedia(query);
    const update = () => setWide(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [query]);
  return wide;
}

export default function BrewDayPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [data, setData] = useState<BrewDay>();
  const [design, setDesign] = useState<RecipeDesign>();
  const [progress, setProgress] = useState<Progress>(NO_PROGRESS);
  const [tab, setTab] = useState<Tab>();
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [unsaved, setUnsaved] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [units, setUnits] = useState<Units>(() => {
    const storage = clientStorage();
    return { gravity: loadGravityUnit(storage), volumes: loadUnits(storage), temps: loadTempUnit(storage) };
  });
  const wide = useWide();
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
      } else if (status === 409) {
        setError((cause as Error).message); // Another brewery is open; the change waits on this phone.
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
        setTab((current) => current ?? currentTab(loaded.steps, merged));
        // The recipe behind the Design, Starter, Water and Ferment tabs; the checklist works without it.
        apiFetch<RecipeDesign>(`/recipe-designs/${loaded.recipe_version_id}`).then(setDesign).catch(() => undefined);
        if (pending) {
          setUnsaved(true);
          void flush();
        }
      })
      .catch((cause: Error) => setError(cause.message));
  }, [id, readPending, flush]);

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

  const steps = useMemo(() => data?.steps ?? [], [data]);
  const extras = useMemo(() => extraSteps(progress), [progress]);
  const ringing = useMemo(() => alarms([...steps, ...extras], progress, now), [steps, extras, progress, now]);
  const ringingKey = ringing.join(",");
  useEffect(() => {
    const fresh = ringingKey.split(",").filter((key) => key && !rung.current.has(key));
    if (fresh.length) ring();
    fresh.forEach((key) => rung.current.add(key));
  }, [ringingKey, ring]);

  const running = [...steps, ...extras].filter((s) => s.timer_minutes && progress.timers[s.key] && !progress.done[s.key]);
  useWakeLock(running.length > 0);

  if (error && !data) return <div className="page-shell compact-page"><div className="alert error" role="alert">{error}</div><Link href={`/batches/${id}`}>Back to the batch</Link></div>;
  if (!data || !tab) return <div className="page-shell compact-page"><p>Loading brew day…</p></div>;

  const { planned } = data;
  const calc = design?.calculations ?? {};
  const number = (value: string | null | undefined) => (value === null || value === undefined || value === "" || !Number.isFinite(Number(value)) ? null : Number(value));
  const row = (metric: string) => number(data.planned_vs_actual.rows.find((item) => item.metric === metric)?.planned);
  const targets: Partial<Record<EntryKey, number | null>> = {
    strike_temperature_c: number(planned.strike_temperature_c),
    mash_ph: number(planned.mash_ph),
    preboil_volume_liters: number(planned.preboil_volume_liters),
    preboil_gravity: row("preboil_gravity"),
    postboil_volume_liters: number(planned.postboil_volume_liters),
    og: row("og"),
    fermenter_volume_liters: number(planned.fermenter_volume_liters),
    pitch_temperature_c: number(design?.process?.fermentation?.steps[0]?.temperature_c),
    fg: row("fg"),
  };
  const grain = steps.find((s) => s.key === "mash-in")?.items?.filter((item) => item.category === "FERMENTABLE" && item.unit === "g") ?? [];
  const measured = (key: EntryKey) => number(progress.entries[key]) ?? targets[key] ?? null;
  const boilOff = targets.preboil_volume_liters && targets.postboil_volume_liters && planned.boil_minutes
    ? (targets.preboil_volume_liters - targets.postboil_volume_liters) / planned.boil_minutes
    : null;
  const context: Omit<GuideContext, "target"> = {
    units,
    grainKg: grain.length ? grain.reduce((sum, item) => sum + Number(item.amount), 0) / 1000 : null,
    strikeLiters: number(planned.strike_liters),
    preboilLiters: measured("preboil_volume_liters"),
    postboilLiters: measured("postboil_volume_liters"),
    fermenterLiters: measured("fermenter_volume_liters"),
    boilOffPerMinute: boilOff,
    entries: progress.entries,
    targets,
  };
  const judge = (key: GuideKey, value: string | undefined, target?: number | null): Guide | null =>
    value === undefined || value === null ? null : guide(key, Number(value), { ...context, target: target === undefined ? targets[key as EntryKey] ?? null : target });

  const day: DayProps = { progress, now, units, change, judge };
  const countdowns = additionCountdowns(steps, progress, now);
  const upcoming = Object.entries(countdowns)
    .filter(([key, left]) => left > 0 && !progress.done[key])
    .sort((a, b) => a[1] - b[1])[0];
  const stepByKey = Object.fromEntries(steps.map((s) => [s.key, s]));
  const counted = steps.filter((s) => !s.optional || progress.done[s.key]);
  const shown: Tab = wide && tab === "timer" ? "mash" : tab;
  const alarmsHref = `/api/v1/lab/batches/${id}/brew-day/alarms.ics`;
  const editHref = `/recipes/${data.recipe_version_id}/edit`;
  const process = design?.process
    ? { process: design.process, calc, batchLiters: Number(design.batch_size_liters) || 0, editHref, units: units.volumes, temps: units.temps }
    : null;

  function details(step: Step) {
    const parts: string[] = [];
    if (step.volume_liters) parts.push(formatVolume(step.volume_liters, units.volumes));
    if (step.temperature_c) parts.push(formatTemp(step.temperature_c, units.temps));
    if (step.planned_volume_liters) parts.push(`aim for ${formatVolume(step.planned_volume_liters, units.volumes)}`);
    if (step.key.startsWith("boil-add")) parts.push(step.boil_minute === null || step.boil_minute === undefined ? "no time in the recipe" : step.boil_minute === 0 ? "at flameout" : `${step.boil_minute} min left`);
    return parts.join(" · ");
  }

  const tabSteps = (key: Tab) => {
    const list = steps.filter((s) => stepTab(s) === key);
    return list.length === 0 ? null : (
      <ol className="bd-steps">
        {list.map((step) => <StepRow key={step.key} step={step} details={details(step)} due={countdowns[step.key]} ringing={ringing.includes(step.key)} {...day} />)}
      </ol>
    );
  };
  const tabDone = (key: Tab) => {
    const list = steps.filter((s) => stepTab(s) === key && !s.optional);
    return list.length > 0 && list.every((s) => progress.done[s.key]);
  };

  // The numbers that matter today: measured once there is a reading, the target until then.
  const mainRest = steps.filter((s) => s.key.startsWith("mash-rest-") && Number(s.temperature_c) >= 60 && Number(s.temperature_c) < 74)
    .sort((a, b) => (b.timer_minutes ?? 0) - (a.timer_minutes ?? 0))[0] ?? stepByKey["mash-rest-0"];
  const restTarget = number(mainRest?.temperature_c);
  const lastRest = mainRest ? readingsFor(progress, mainRest.key).at(-1)?.[1].temperature_c : undefined;
  const vital = (label: string, key: EntryKey, format: (value: number) => string) => {
    const value = number(progress.entries[key]);
    const target = targets[key] ?? null;
    return { label, value: value === null ? null : format(value), target: target === null ? "–" : format(target), status: value === null ? "" : judge(key, String(value))?.status ?? "" };
  };
  const vitals = [
    {
      label: "Mash temp",
      value: lastRest ?? progress.entries.mash_temperature_c ? formatTemp(lastRest ?? progress.entries.mash_temperature_c, units.temps, 1) : null,
      target: formatTemp(restTarget, units.temps),
      status: judge("rest_temperature", lastRest ?? progress.entries.mash_temperature_c, restTarget)?.status ?? "",
    },
    vital("Mash pH", "mash_ph", (v) => v.toFixed(2)),
    vital("Pre-boil", "preboil_gravity", (v) => formatGravity(v, units.gravity)),
    vital("Pre-boil vol", "preboil_volume_liters", (v) => formatVolume(v, units.volumes)),
    vital("OG", "og", (v) => formatGravity(v, units.gravity)),
    vital("Fermenter", "fermenter_volume_liters", (v) => formatVolume(v, units.volumes)),
  ];

  function toggleTemps() {
    const temps = units.temps === "us" ? "metric" : "us";
    saveTempUnit(window.localStorage, temps);
    setUnits({ ...units, temps });
  }
  function toggleGravity() {
    const gravity = units.gravity === "sg" ? "plato" : "sg";
    saveGravityUnit(window.localStorage, gravity);
    setUnits({ ...units, gravity });
  }
  const noRecipe = <p className="muted">Loading the recipe…</p>;

  return (
    <div className="page-shell compact-page brew-day-page">
      <header className="bd-head">
        <div>
          <div className="eyebrow"><Link href={`/recipes/${data.recipe_version_id}`}>{data.recipe_name} v{data.version_number}</Link> · <Link href={`/batches/${id}`}>{data.label}</Link></div>
          <h1>Brew day <InfoTip topic="brewDay" label="brew day" /> <span className="muted">{counted.filter((s) => progress.done[s.key]).length}/{counted.length} steps{unsaved ? " · saving…" : ""}</span></h1>
        </div>
        <div className="bd-tools">
          <button type="button" className="bd-switch" aria-label={`Temperature in ${units.temps === "us" ? "°F, switch to °C" : "°C, switch to °F"}`} onClick={toggleTemps}>
            <span className={units.temps === "us" ? "on" : ""}>°F</span><span className={units.temps === "metric" ? "on" : ""}>°C</span>
          </button>
          <button type="button" className="bd-switch" aria-label={`Gravity in ${units.gravity === "sg" ? "SG, switch to °P" : "°P, switch to SG"}`} onClick={toggleGravity}>
            <span className={units.gravity === "sg" ? "on" : ""}>SG</span><span className={units.gravity === "plato" ? "on" : ""}>°P</span>
          </button>
        </div>
      </header>

      <div className="vitals bd-vitals" aria-label="Measured against target">
        {vitals.map((item) => (
          <div key={item.label} className={item.status}>
            <span>{item.label}</span>
            <strong>{item.value ?? "–"}</strong>
            <small>target {item.target}</small>
          </div>
        ))}
      </div>

      {data.split && (
        <p className="split-note">
          {data.split.second
            ? <>This fermenter is filled from the brew day of <Link href={`/batches/${data.split.other_batch_id}/brew-day`}>{data.split.other_label}</Link>. Do the mash and boil there; they show up here. Here you only pitch the yeast and add what&apos;s listed under Ferment.</>
            : <>One brew day, two fermenters. Half of this wort goes to <Link href={`/batches/${data.split.other_batch_id}/brew-day`}>{data.split.other_label}</Link>, which gets this brew day copied to it. Yeast and dry hops here are for one fermenter.</>}
        </p>
      )}
      {error && <div className="alert error" role="alert">{error}</div>}
      {unsaved && <p className="muted small bd-unsaved">Not saved yet. Changes are kept on this device and sent when the connection is back.</p>}

      <div className="bd-layout">
        <div>
          <div className="tab-bar bd-tabs" role="tablist" aria-label="Brew day sections">
            {TABS.filter(([key]) => !(wide && key === "timer")).map(([key, label]) => (
              <button key={key} type="button" role="tab" aria-selected={shown === key} className={shown === key ? "active" : ""} onClick={() => setTab(key)}>{label}{tabDone(key) ? " ✓" : ""}</button>
            ))}
          </div>
          <div className="bd-panel" role="tabpanel" aria-label={TABS.find(([key]) => key === shown)?.[1]}>
            {shown === "design" && (
              <>
                <section className="card compact-card" aria-label="Recipe">
                  <dl className="spec-list">
                    <div><dt>OG</dt><dd>{formatGravity(calc.og, units.gravity)}</dd></div>
                    <div><dt>FG</dt><dd>{formatGravity(calc.fg_estimate, units.gravity)}</dd></div>
                    <div><dt>IBU</dt><dd>{number(calc.ibu_estimate)?.toFixed(0) ?? "–"}</dd></div>
                    <div><dt>SRM</dt><dd>{number(calc.color_srm_estimate)?.toFixed(1) ?? "–"}</dd></div>
                    <div><dt>Batch</dt><dd>{formatVolume(planned.fermenter_volume_liters, units.volumes)}</dd></div>
                    <div><dt>Boil</dt><dd>{planned.boil_minutes} min</dd></div>
                    <div><dt>Total water</dt><dd>{formatVolume(calc.total_liquor_liters, units.volumes)}</dd></div>
                    <div><dt>Equipment</dt><dd>{design?.process?.equipment?.name ?? "–"}</dd></div>
                  </dl>
                  <h3 className="process-heading">Ingredients</h3>
                  <ul className="bd-items bd-columns">
                    {steps.flatMap((s) => s.items ?? []).map((item, index) => <li key={index}>{formatItem(item, units)}</li>)}
                  </ul>
                </section>
                <StockCard batchId={id} />
              </>
            )}
            {shown === "starter" && (process ? <YeastTab {...process} /> : noRecipe)}
            {shown === "water" && (
              <>
                {tabSteps("water")}
                {process ? <WaterTab {...process} /> : noRecipe}
              </>
            )}
            {shown === "mash" && tabSteps("mash")}
            {shown === "boil" && (
              <>
                <p className="small muted bd-hint">Gravity: type what the meter shows, SG or °P. <InfoTip topic="gravityReading" label="gravity readings" /></p>
                {tabSteps("boil")}
              </>
            )}
            {shown === "ferment" && (
              <>
                {tabSteps("ferment")}
                <FermentationCard batchId={id} units={units} version={`${data.progress.done.pitch} ${progress.done.pitch} ${unsaved}`} />
                <section className="card compact-card" aria-label="Final gravity">
                  <h3 className="process-heading">Final gravity</h3>
                  <Entries keys={["fg"]} {...day} />
                </section>
                {process ? <FermentTab {...process} /> : noRecipe}
              </>
            )}
            {shown !== "timer" && <LearnCard key={shown} path={`batches/${id}?step=${shown}`} title="Learn for this step" newTab />}
            {shown === "timer" && <TimersPanel steps={steps} extras={extras} alarmsHref={alarmsHref} heading={false} {...day} />}
            {shown === "results" && (
              <>
                <section className="card compact-card" aria-label="Notes">
                  <h3 className="process-heading">Notes</h3>
                  <form className="bd-log" onSubmit={(event) => {
                    event.preventDefault();
                    if (!note.trim()) return;
                    change({ notes: { [newKey()]: { at: new Date().toISOString(), text: note.trim() } } });
                    setNote("");
                  }}>
                    <input className="wide" aria-label="Brew-day note" placeholder="What happened?" maxLength={2000} value={note} onChange={(event) => setNote(event.target.value)} />
                    <button type="submit" className="tool-button" disabled={!note.trim()}>Add note</button>
                  </form>
                  <ul className="bd-notes">
                    {Object.entries(progress.notes).sort((a, b) => a[1].at.localeCompare(b[1].at)).map(([key, item]) => (
                      <li key={key}>
                        <time className="muted">{new Date(item.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</time>
                        <span>{item.text}</span>
                        <button type="button" className="bd-remove" aria-label="Remove note" onClick={() => change({ notes: { [key]: null } })}>×</button>
                      </li>
                    ))}
                  </ul>
                </section>
                <PlannedVsActualCard data={data.planned_vs_actual} gravityUnit={units.gravity} />
                <div className="button-row"><Link className="tool-button primary-tool" href={`/batches/${id}`}>Go to the batch</Link></div>
                <CancelBrew
                  what="Removes this batch with its brew-day progress and Tilt readings. The recipe is not touched."
                  onConfirm={async (reason) => {
                    await apiFetch(`/lab/batches/${id}?reason=${encodeURIComponent(reason)}`, { method: "DELETE" });
                    router.push("/brews");
                  }}
                />
              </>
            )}
          </div>
        </div>
        {wide && <TimersPanel steps={steps} extras={extras} alarmsHref={alarmsHref} {...day} />}
      </div>

      {!wide && (running.length > 0 || upcoming || ringing.length > 0) && (
        <div className="bd-now" aria-label="Running timers">
          {running.map((s) => {
            const left = timerLeft(s, progress, now)!;
            const paused = Boolean(progress.paused[s.key]);
            return (
              <div key={s.key} className={left <= 0 ? "alarm" : ""}>
                <span>{s.is_boil ? "Boil" : s.title}{paused ? " · paused" : ""}</span>
                <strong>{left > 0 ? formatClock(left) : `Done ${formatClock(left)}`}</strong>
                <button type="button" aria-label={`${paused ? "Resume" : "Pause"} ${s.title}`} onClick={() => change(paused ? resumeTimer(s.key, progress) : pauseTimer(s.key))}>{paused ? "▶" : "❚❚"}</button>
              </div>
            );
          })}
          {ringing.filter((key) => stepByKey[key]?.phase === "boil" && !stepByKey[key].is_boil).map((key) => (
            <div key={key} className="alarm"><span>Add now</span><strong>{stepByKey[key].title.replace(/^Add /, "")}</strong></div>
          ))}
          {upcoming && <div><span>Next: {stepByKey[upcoming[0]].title.replace(/^Add /, "")}</span><strong>{formatClock(upcoming[1])}</strong></div>}
        </div>
      )}
    </div>
  );
}
