/** The Fermentation menu: what each batch is doing in words, the chart, and reading a
 * Tilt log file. The forecast itself is worked out by the API. */
import { sgToPlato, type GravityUnit } from "./gravity";
import type { Reading } from "./lab";
import { fToC } from "./process";
import type { Units } from "./brewday";

export type FermentStatus = "waiting" | "fermenting" | "stalled" | "stable" | "finished";
export type FermentRow = {
  id: string;
  label: string;
  recipe_name: string;
  version_number: number;
  recipe_version_id: string;
  fermenter: string | null;
  fermenter_volume_liters: string | null;
  stage: "brewing" | "fermenting" | "finished" | "packaged";
  status: FermentStatus;
  warnings: string[];
  pitched_at: string | null;
  days: number | null;
  og: string | null;
  fg: string | null;
  gravity: string | null;
  temperature_c: string | null;
  drop_24h: number | null;
  last_reading_at: string | null;
  last_source: string | null;
  schedule: { name: string; temperature_c: number } | null;
  expected_fg: string | null;
  expected_days: number;
  history_batches: number;
  tilt_offset_points: number;
  finish_at: string | null;
  finish_early: string | null;
  finish_late: string | null;
};
export type LogReading = Reading & { source: string; fermenter: string | null; comment: string | null };
export type FermentDetail = FermentRow & { curve: { at: string; gravity: string }[]; readings: LogReading[] };
export type FermentOverview = {
  batches: FermentRow[];
  waiting: { id: string; label: string; recipe_name: string | null }[];
  old_sessions: { id: string; started_at: string | null }[];
};

const HOUR = 3_600_000;
const DAY = 24 * HOUR;

export const STATUS: Record<FermentStatus, { label: string; tone: "ok" | "warn" | "off" | "plain" }> = {
  waiting: { label: "Not started yet", tone: "plain" },
  fermenting: { label: "Fermenting", tone: "ok" },
  stalled: { label: "Stalled", tone: "off" },
  stable: { label: "Looks finished", tone: "ok" },
  finished: { label: "Ready to package", tone: "plain" },
};

/** "3" reads as "Fermenter 3"; a name such as "FV2" or "Conical" stays as typed. */
export function fermenterName(fermenter: string | null | undefined): string {
  if (!fermenter) return "No fermenter set";
  return /^\d+$/.test(fermenter) ? `Fermenter ${fermenter}` : fermenter;
}

export const shortDate = (at: string | number) =>
  new Date(at).toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
export const logTime = (at: string) =>
  new Date(at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

/** When it should be done, in one line. */
export function finishText(row: FermentRow, now: number): string {
  if (row.status === "finished") return "Final gravity recorded";
  if (row.status === "stable") return "Flat for 2 days";
  if (row.status === "stalled") return "No finish date while it is stalled";
  if (row.finish_at && row.finish_early && row.finish_late) {
    if (Date.parse(row.finish_at) <= now + 12 * HOUR) return `Any time now, by ${shortDate(row.finish_late)}`;
    const [early, late] = [shortDate(row.finish_early), shortDate(row.finish_late)];
    return early === late ? `About ${early}` : `About ${shortDate(row.finish_at)} (${early} to ${late})`;
  }
  if (row.pitched_at) {
    const due = Date.parse(row.pitched_at) + row.expected_days * DAY;
    return due > now ? `Around ${shortDate(due)}, before any forecast` : "Needs readings for a forecast";
  }
  return "Needs readings for a forecast";
}

/** What the forecast rests on, so the brewer knows how far to trust it. */
export function basisText(row: FermentRow): string {
  const from = row.history_batches
    ? `your last ${row.history_batches === 1 ? "batch" : `${row.history_batches} batches`} of this recipe`
    : "the recipe";
  if (!row.finish_at) return `Expected final gravity and time come from ${from}. The forecast starts once gravity has dropped about 4 points.`;
  return `Worked out from your readings and ${from}. There is about an 80% chance it finishes inside the dates shown, and they get closer together as readings come in.`;
}

export type Warning = { title: string; todo: string[] };

/** Plain-language warnings. Too warm and too cold are left to the brew-day guide, which has the amounts. */
export function warningTexts(row: FermentRow): Warning[] {
  const texts: Record<string, Warning> = {
    slow_start: {
      title: "Slow to start: gravity has barely moved since the yeast went in",
      todo: [
        "Check the beer temperature against the yeast's range and warm it if it is low.",
        "Look for foam or a krausen ring. A Tilt stuck on the wall or in foam can also read flat, so check with your meter.",
        "If a meter reading shows no drop after 72 hours, pitch fresh yeast.",
      ],
    },
    stalled: {
      title: "Stalled: gravity has dropped less than 1 point in 36 hours and is still well above the expected finish",
      todo: [
        "Check it with your meter first. A Tilt can stick or carry yeast.",
        "Warm the beer by 3 to 5°F (2 to 3°C) and gently rouse the yeast.",
        "If it is still flat after 3 days, it may simply have finished high (a hot mash or a lot of crystal malt), or it needs fresh, active yeast.",
        "Don't bottle it yet: if it restarts, bottles can burst.",
      ],
    },
    temperature_fell: {
      title: "The beer is at least 3.5°F (2°C) cooler than it was earlier in fermentation",
      todo: ["A drop in temperature often stops the yeast. Bring it back up to the earlier temperature."],
    },
    tilt_quiet: {
      title: `No Tilt reading since ${row.last_reading_at ? logTime(row.last_reading_at) : "the start"}`,
      todo: ["Check that the phone or tablet running the Tilt app is on, near the fermenter and on your home network.", "Check the Tilt's battery."],
    },
    reading_due: {
      title: `Last reading was ${row.last_reading_at ? shortDate(row.last_reading_at) : "a while ago"}`,
      todo: ["Take a gravity reading so the forecast stays right."],
    },
  };
  return row.warnings.flatMap((code) => (texts[code] ? [texts[code]] : []));
}

/** Gravity lost in a day: points for SG, °P when that is the unit. */
export function formatDrop(row: Pick<FermentRow, "drop_24h" | "gravity">, unit: GravityUnit): string {
  if (row.drop_24h === null || !row.gravity) return "–";
  const drop = Math.max(row.drop_24h, 0);
  if (unit === "sg") return `${drop.toFixed(0)} pts`;
  const now = Number(row.gravity);
  return `${(sgToPlato(now + drop / 1000) - sgToPlato(now)).toFixed(1)} °P`;
}

/** The log without a Tilt row every 15 minutes: every hand reading, and the last device reading of each day. */
export function dailyLog(readings: LogReading[]): LogReading[] {
  const last = new Map<string, string>();
  for (const r of readings) if (r.source !== "manual") last.set(new Date(r.taken_at).toDateString(), r.id);
  const keep = new Set(last.values());
  return readings.filter((r) => r.source === "manual" || keep.has(r.id));
}

// ---------- chart ----------

export type Dot = { t: number; v: number };

/** Round tick values covering [lo, hi], about `count` of them. */
export function ticks(lo: number, hi: number, count = 4): number[] {
  const span = hi - lo || 1;
  const power = 10 ** Math.floor(Math.log10(span / count));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => span / s <= count) ?? 10 * power;
  const out: number[] = [];
  for (let i = Math.ceil(lo / step - 1e-9); i * step <= hi + step * 1e-6; i++) out.push(Number((i * step).toFixed(6)));
  return out;
}

/** Readings as plotted: device gravity shifted to agree with the bench meter, in the shown units. */
export function series(detail: Pick<FermentDetail, "readings" | "tilt_offset_points">, units: Units): { gravity: Dot[]; temperature: Dot[] } {
  const show = (sg: number) => (units.gravity === "plato" ? sgToPlato(sg) : sg);
  const gravity: Dot[] = [];
  const temperature: Dot[] = [];
  for (const r of detail.readings) {
    const t = Date.parse(r.taken_at);
    if (r.gravity !== null) gravity.push({ t, v: show(Number(r.gravity) + (r.source === "manual" ? 0 : detail.tilt_offset_points / 1000)) });
    if (r.temperature_c !== null) temperature.push({ t, v: units.temps === "metric" ? Number(r.temperature_c) : Number(r.temperature_c) * 1.8 + 32 });
  }
  return { gravity, temperature };
}

// ---------- Tilt log file ----------

export type TiltRow = { taken_at: string; gravity: string | null; temperature_c: string | null; device: string; comment: string | null };
/** One Tilt and beer in the file; a log often holds several. */
export type TiltGroup = { name: string; rows: TiltRow[] };

function splitLine(line: string, separator: string): string[] {
  const cells: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (c === '"') {
      if (quoted && line[i + 1] === '"') { cell += '"'; i++; } else quoted = !quoted;
    } else if (c === separator && !quoted) {
      cells.push(cell.trim());
      cell = "";
    } else cell += c;
  }
  return [...cells, cell.trim()];
}

/** A log time in this device's own time zone: spreadsheet day number, or a written date. */
function logDate(text: string): Date | null {
  const serial = Number(text);
  if (text && Number.isFinite(serial)) {
    if (serial < 30_000 || serial > 80_000) return null;
    const day = Math.floor(serial);
    return new Date(1899, 11, 30 + day, 0, 0, Math.round((serial - day) * 86_400));
  }
  const parsed = new Date(text);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

/** Read a Tilt log saved as CSV (columns Timepoint, SG, Temp, Color, Beer, Comment, in any order,
 * with anything above or beside them ignored). */
export function parseTiltLog(text: string): TiltGroup[] {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/);
  let separator = ",";
  let columns: { time: number; sg: number; temp: number; color: number; beer: number; comment: number } | null = null;
  let celsius = false;
  const groups = new Map<string, TiltRow[]>();
  for (const line of lines) {
    if (!columns) {
      for (const candidate of [",", ";", "\t"]) {
        const head = splitLine(line, candidate).map((c) => c.toLowerCase());
        const find = (test: RegExp) => head.findIndex((c) => test.test(c));
        const sg = find(/^(sg|gravity|specific gravity)\b/);
        const time = [/^timepoint/, /^timestamp/, /^(date|time)/].map(find).find((i) => i >= 0) ?? -1;
        if (sg >= 0 && time >= 0) {
          separator = candidate;
          const temp = find(/^temp/);
          celsius = temp >= 0 && /°\s*c|\(c\)|celsius/.test(head[temp]);
          columns = { time, sg, temp, color: find(/^colou?r/), beer: find(/^beer/), comment: find(/^comment/) };
          break;
        }
      }
      continue;
    }
    const cells = splitLine(line, separator);
    const at = (i: number) => (i >= 0 ? cells[i] ?? "" : "");
    const when = logDate(at(columns.time));
    if (!when) continue;
    const number = (raw: string) => (raw === "" ? NaN : Number(separator === ";" ? raw.replace(",", ".") : raw));
    let sg = number(at(columns.sg));
    if (sg > 500) sg /= 1000;
    const temp = number(at(columns.temp));
    const tempC = celsius ? temp : fToC(temp);
    const gravity = sg >= 0.98 && sg <= 1.2 ? sg.toFixed(4) : null;
    const temperature_c = tempC >= -10 && tempC <= 60 ? tempC.toFixed(2) : null;
    if (gravity === null && temperature_c === null) continue;
    const color = at(columns.color);
    const name = [color && `Tilt ${color}`, at(columns.beer)].filter(Boolean).join(" · ") || "Tilt";
    const rows = groups.get(name) ?? [];
    rows.push({
      taken_at: when.toISOString(), gravity, temperature_c,
      device: `Tilt ${color}`.trim().slice(0, 60), comment: at(columns.comment).slice(0, 500) || null,
    });
    groups.set(name, rows);
  }
  if (!columns) throw new Error("This file has no Timepoint and SG columns. Save the Tilt log as a .csv file and pick that.");
  if (groups.size === 0) throw new Error("No readings found in this file.");
  return [...groups].map(([name, rows]) => ({ name, rows }));
}
