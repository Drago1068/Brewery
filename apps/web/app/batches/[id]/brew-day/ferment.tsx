"use client";

import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import { entryLabel, parseEntry, type Progress, type Units } from "@/lib/brewday";
import { formatGravity } from "@/lib/gravity";
import type { Reading } from "@/lib/lab";
import { formatTemp, tempLabel, type Fermentation } from "@/lib/process";
import { InfoTip } from "@/app/components/info-tip";

import { GuideNote, type DayProps } from "./parts";

const DAY = 86_400_000;

/** The schedule step the beer is in today, counted from when the yeast was pitched. */
export function scheduleStep(fermentation: Fermentation | null | undefined, pitchedAt: string | undefined, now: number) {
  const steps = fermentation?.steps ?? [];
  if (!pitchedAt || steps.length === 0) return null;
  const day = (now - Date.parse(pitchedAt)) / DAY;
  let start = 0;
  for (const step of steps) {
    const end = start + (Number(step.days) || 0);
    if (day < end) {
      const from = Number(step.temperature_c);
      const to = step.end_temperature_c ? Number(step.end_temperature_c) : from;
      return { step, day: Math.floor(day) + 1, target: from + ((to - from) * (day - start)) / (end - start) };
    }
    start = end;
  }
  return null;
}

/** Fermentation gravity and temperature by hand, listed with whatever the Tilt sends. */
export function FermentLog({ batchId, fermentation, progress, now, units, judge }: {
  batchId: string;
  fermentation: Fermentation | null | undefined;
  progress: Progress;
  units: Units;
} & Pick<DayProps, "now" | "judge">) {
  const [readings, setReadings] = useState<Reading[]>([]);
  const [gravity, setGravity] = useState("");
  const [temperature, setTemperature] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<Reading[]>(`/lab/batches/${batchId}/readings`).then(setReadings).catch((cause: Error) => setError(cause.message));
  }, [batchId]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const add = () => run(async () => {
    const body = { gravity: parseEntry("fg", gravity, units), temperature_c: parseEntry("pitch_temperature_c", temperature, units) };
    if (temperature.trim() && body.temperature_c === null) throw new Error("Temperature must be a number");
    const saved = await apiFetch<Reading>(`/lab/batches/${batchId}/readings`, { method: "POST", body: JSON.stringify(body) });
    setReadings((current) => [...current, saved]);
    setGravity("");
    setTemperature("");
  });
  const remove = (id: string) => run(async () => {
    await apiFetch(`/lab/batches/${batchId}/readings/${id}`, { method: "DELETE" });
    setReadings((current) => current.filter((reading) => reading.id !== id));
  });

  const current = scheduleStep(fermentation, progress.done.pitch, now);
  const latest = readings.at(-1);
  return (
    <section className="card compact-card" aria-label="Fermentation readings">
      <h3 className="process-heading">Readings <InfoTip topic="gravityReading" label="gravity readings" /></h3>
      {current && <p className="small">Day {current.day}: {current.step.name}, {formatTemp(current.target, units.temps)}</p>}
      <form className="bd-log" onSubmit={(event) => { event.preventDefault(); void add(); }}>
        <input aria-label={entryLabel("fg", units).replace("FG", "Gravity")} inputMode="decimal" placeholder={units.gravity === "plato" ? "Gravity °P" : "Gravity SG"} value={gravity} onChange={(event) => setGravity(event.target.value)} />
        <input aria-label={`Beer temperature (${tempLabel(units.temps)})`} inputMode="decimal" placeholder={`Temp ${tempLabel(units.temps)}`} value={temperature} onChange={(event) => setTemperature(event.target.value)} />
        <button type="submit" className="tool-button" disabled={busy || (!gravity.trim() && !temperature.trim())}>Add reading</button>
      </form>
      {error && <p className="field-error" role="alert">{error}</p>}
      {latest?.temperature_c && current && <GuideNote guide={judge("ferment_temperature", latest.temperature_c, current.target)} />}
      {readings.length > 0 && (
        <div className="process-table bd-ferment-table" role="table" aria-label="Latest readings">
          {readings.slice(-6).reverse().map((reading) => (
            <div role="row" key={reading.id}>
              <span>{new Date(reading.taken_at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}</span>
              <strong>{reading.gravity ? formatGravity(reading.gravity, units.gravity) : "–"}</strong>
              <span>{formatTemp(reading.temperature_c, units.temps, 1)}</span>
              {reading.source === "manual"
                ? <button type="button" className="bd-remove" aria-label="Remove reading" disabled={busy} onClick={() => remove(reading.id)}>×</button>
                : <small className="muted">{reading.device ?? reading.source}</small>}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
