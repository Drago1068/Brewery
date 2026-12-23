"use client";

import { useState } from "react";

import {
  addMinutes,
  entryLabel,
  entryText,
  formatClock,
  formatItem,
  newKey,
  parseEntry,
  pauseTimer,
  readingsFor,
  resumeTimer,
  startTimer,
  stopTimer,
  timerLeft,
  TIMER_PRESETS,
  type BrewDayChange,
  type EntryKey,
  type Progress,
  type Step,
  type Units,
} from "@/lib/brewday";
import type { Guide, GuideKey } from "@/lib/brewGuide";
import { formatTemp, tempLabel, tempToC } from "@/lib/process";
import { InfoTip } from "@/app/components/info-tip";

export type DayProps = {
  progress: Progress;
  now: number;
  units: Units;
  change: (delta: BrewDayChange) => void;
  /** Judge a stored reading; `target` replaces the recipe's own target (each rest has one). */
  judge: (key: GuideKey, value: string | undefined, target?: number | null) => Guide | null;
};

/** On target in one line; off target with the causes and what to do. */
export function GuideNote({ guide, open = true }: { guide: Guide | null; open?: boolean }) {
  if (!guide) return null;
  if (guide.status === "ok") return <p className="bd-guide ok">{guide.summary}</p>;
  return (
    <details className={`bd-guide ${guide.status}`} open={open}>
      <summary>{guide.summary}</summary>
      <div className="bd-guide-columns">
        <div><strong>What to do</strong><ul>{guide.fixes.map((fix) => <li key={fix}>{fix}</li>)}</ul></div>
        <div><strong>Likely reasons</strong><ul>{guide.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul></div>
      </div>
    </details>
  );
}

/** One reading box. Remounted (by key) when the units or the stored value change. */
function EntryField({ entry, progress, units, change }: { entry: EntryKey } & Pick<DayProps, "progress" | "units" | "change">) {
  const stored = progress.entries[entry];
  const shown = entryText(entry, stored, units);
  const [text, setText] = useState(shown);
  const [error, setError] = useState("");

  function save() {
    // Leaving the box untouched must not store a value rounded for display.
    if (text.trim() === shown) return;
    try {
      const value = parseEntry(entry, text, units);
      setError("");
      change({ entries: { [entry]: value } });
      setText(entryText(entry, value, units));
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  return (
    <label>
      {entryLabel(entry, units)}
      <input
        inputMode="decimal"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onBlur={save}
        onKeyDown={(event) => { if (event.key === "Enter") event.currentTarget.blur(); }}
      />
      {error && <span className="field-error" role="alert">{error}</span>}
    </label>
  );
}

export function Entries({ keys, done, progress, units, change, judge }: { keys: EntryKey[]; done?: boolean } & DayProps) {
  if (keys.length === 0) return null;
  const notes = keys.map((key) => ({ key, guide: judge(key, progress.entries[key]) })).filter((n) => n.guide);
  return (
    <>
      <div className="bd-entries">
        {keys.map((key) => (
          <EntryField key={`${key}|${progress.entries[key] ?? ""}|${units.gravity}|${units.temps}|${units.volumes}`} entry={key} progress={progress} units={units} change={change} />
        ))}
      </div>
      {notes.map((note) => <GuideNote key={`${note.key}${done}`} guide={note.guide} open={!done} />)}
    </>
  );
}

/** Start, pause, resume, one minute more or less, and reset. */
export function TimerControls({ step, progress, now, change }: { step: Step } & Pick<DayProps, "progress" | "now" | "change">) {
  const left = timerLeft(step, progress, now);
  const paused = Boolean(progress.paused[step.key]);
  if (left === null) {
    return (
      <div className="bd-timer">
        <button type="button" className="tool-button primary-tool" onClick={() => change(startTimer(step.key))}>
          {step.is_boil ? `Start ${step.timer_minutes} min boil` : `Start ${step.timer_minutes} min`}
        </button>
      </div>
    );
  }
  return (
    <div className="bd-timer">
      <strong role="timer" aria-label={`${step.title} timer`} className={left <= 0 ? "over" : paused ? "paused" : ""}>{formatClock(left)}</strong>
      {paused
        ? <button type="button" className="tool-button primary-tool" onClick={() => change(resumeTimer(step.key, progress))}>Resume</button>
        : <button type="button" className="tool-button" onClick={() => change(pauseTimer(step.key))}>Pause</button>}
      <button type="button" className="tool-button" aria-label={`Take a minute off ${step.title}`} onClick={() => change(addMinutes(step.key, progress, -1))}>−1</button>
      <button type="button" className="tool-button" aria-label={`Add a minute to ${step.title}`} onClick={() => change(addMinutes(step.key, progress, 1))}>+1</button>
      <button type="button" className="tool-button" onClick={() => change(stopTimer(step.key))}>Reset</button>
    </div>
  );
}

/** Temperatures taken during one mash rest, judged against that rest's target. */
export function TemperatureLog({ step, progress, units, change, judge }: { step: Step } & DayProps) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const taken = readingsFor(progress, step.key);
  const latest = taken.at(-1)?.[1];
  const done = Boolean(progress.done[step.key]);

  function add() {
    if (!text.trim()) return;
    const celsius = tempToC(text.trim().replace(",", "."), units.temps);
    if (celsius === null || Number(celsius) < 0 || Number(celsius) > 100) {
      setError(`Type a temperature in ${tempLabel(units.temps)}`);
      return;
    }
    setError("");
    setText("");
    change({ readings: { [newKey()]: { step: step.key, at: new Date().toISOString(), temperature_c: celsius } } });
  }

  return (
    <>
      <form className="bd-log" onSubmit={(event) => { event.preventDefault(); add(); }}>
        <input aria-label={`${step.title} temperature (${tempLabel(units.temps)})`} inputMode="decimal" placeholder={`Temp ${tempLabel(units.temps)}`} value={text} onChange={(event) => setText(event.target.value)} />
        <button type="submit" className="tool-button">Add reading</button>
        {taken.map(([key, reading]) => (
          <span className="bd-reading" key={key}>
            <strong>{formatTemp(reading.temperature_c, units.temps, 1)}</strong> {new Date(reading.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}
            <button type="button" aria-label={`Remove ${formatTemp(reading.temperature_c, units.temps, 1)} reading`} onClick={() => change({ readings: { [key]: null } })}>×</button>
          </span>
        ))}
      </form>
      {error && <p className="field-error" role="alert">{error}</p>}
      <GuideNote key={String(done)} open={!done} guide={judge("rest_temperature", latest?.temperature_c, step.temperature_c ? Number(step.temperature_c) : null)} />
    </>
  );
}

type StepRowProps = DayProps & { step: Step; details: string; due?: number; ringing: boolean };

/** One line of the day: tick it, with its timer, amounts and readings underneath. */
export function StepRow({ step, details, due, ringing, ...day }: StepRowProps) {
  const { progress, units, change } = day;
  const done = Boolean(progress.done[step.key]);
  const isRest = step.key.startsWith("mash-rest-") || step.key === "mash-out";
  const addition = step.key.startsWith("boil-add");
  return (
    <li className={`bd-step${done ? " done" : ""}${ringing ? " alarm" : ""}`}>
      <button type="button" className="bd-tick" aria-pressed={done} aria-label={`${done ? "Untick" : "Tick"} ${step.title}`}
        onClick={() => change({ done: { [step.key]: done ? null : new Date().toISOString() } })}>{done ? "✓" : ""}</button>
      <div className="bd-body">
        <div className="bd-line">
          <strong>{step.title}</strong>
          {step.optional && <span className="bd-optional">optional <InfoTip topic="mashOutOptional" label="mash out" /></span>}
          {details && <small>{details}</small>}
          {addition && step.items?.[0] && <small>{formatItem(step.items[0], units).replace(` ${step.items[0].name}`, "")}</small>}
          {addition && due !== undefined && !done && <small className="bd-due">{due > 0 ? `in ${formatClock(due)}` : "add now"}</small>}
          {step.timer_minutes && !done ? <TimerControls step={step} {...day} /> : null}
        </div>
        {step.items && step.items.length > 0 && !addition && (
          <ul className="bd-items">{step.items.map((item, index) => <li key={index}>{formatItem(item, units)}</li>)}</ul>
        )}
        {isRest && <TemperatureLog step={step} {...day} />}
        <Entries keys={step.measure ?? []} done={done} {...day} />
      </div>
    </li>
  );
}

/** Every timer of the day in one list, plus the brewer's own. */
export function TimersPanel({ steps, extras, alarmsHref, heading = true, ...day }: DayProps & { steps: Step[]; extras: Step[]; alarmsHref: string; heading?: boolean }) {
  const { progress, change } = day;
  const [name, setName] = useState("");
  const [minutes, setMinutes] = useState("");
  const timed = steps.filter((s) => s.timer_minutes && !(s.optional && progress.done[s.key]));

  function add(timer: { name: string; minutes: number }) {
    const key = newKey();
    change({ extra: { [key]: timer }, ...startTimer(key) });
  }

  const length = Number(minutes);
  const valid = Number.isInteger(length) && length >= 1 && length <= 10080;
  return (
    <section className="card compact-card bd-timers" aria-label="Timers">
      {heading && <h2 className="compact-title">Timers</h2>}
      <ul className="bd-timer-list">
        {[...timed, ...extras].map((step) => {
          const done = Boolean(progress.done[step.key]);
          return (
            <li key={step.key} className={done ? "done" : ""}>
              <span>{step.title}{step.temperature_c ? <small> {formatTemp(step.temperature_c, day.units.temps)}</small> : null}</span>
              {done ? <small>Done</small> : <TimerControls step={step} {...day} />}
              {step.phase === "extra" && <button type="button" className="bd-remove" aria-label={`Remove ${step.title} timer`} onClick={() => change({ extra: { [step.key]: null }, ...stopTimer(step.key) })}>×</button>}
            </li>
          );
        })}
      </ul>
      <form className="bd-add-timer" onSubmit={(event) => {
        event.preventDefault();
        if (!valid) return;
        add({ name: name.trim() || "Timer", minutes: length });
        setName("");
        setMinutes("");
      }}>
        <input aria-label="Timer name" placeholder="Your own timer" maxLength={80} value={name} onChange={(event) => setName(event.target.value)} />
        <input aria-label="Timer minutes" placeholder="min" inputMode="numeric" value={minutes} onChange={(event) => setMinutes(event.target.value)} />
        <button type="submit" className="tool-button" disabled={!valid}>Start</button>
      </form>
      <div className="choices bd-presets" aria-label="Quick timers">
        {TIMER_PRESETS.map((preset) => (
          <button type="button" key={preset.name} className="chip" onClick={() => add(preset)}>{preset.name} {preset.minutes >= 60 ? `${preset.minutes / 60} h` : `${preset.minutes} min`}</button>
        ))}
      </div>
      <a className="small bd-alarm-link" href={alarmsHref}>Put these alarms in my phone&apos;s calendar</a>
    </section>
  );
}
