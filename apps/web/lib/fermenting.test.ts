import { describe, expect, it } from "vitest";

import { US_UNITS } from "./brewday";
import { dailyLog, fermenterName, finishText, formatDrop, parseTiltLog, series, ticks, warningTexts, type FermentRow, type LogReading } from "./fermenting";

const NOW = new Date(2026, 11, 23, 12).getTime();
const at = (days: number) => new Date(NOW + days * 86_400_000).toISOString();
const row = (change: Partial<FermentRow>): FermentRow => ({
  id: "1", label: "Batch 12", recipe_name: "Porter", version_number: 1, recipe_version_id: "2", fermenter: "3", fermenter_volume_liters: null,
  stage: "fermenting", status: "fermenting", warnings: [], pitched_at: at(-2), days: 2, og: "1.0600", fg: null, gravity: "1.0300", temperature_c: "20.00",
  drop_24h: 12, last_reading_at: at(0), last_source: "tilt", schedule: null, expected_fg: "1.0140", expected_days: 7, history_batches: 0,
  tilt_offset_points: 0, finish_at: null, finish_early: null, finish_late: null, ...change,
});
const reading = (id: string, days: number, source: string, gravity = "1.0300"): LogReading => ({ id, taken_at: at(days), gravity, temperature_c: "20.00", source, device: null, fermenter: "3", comment: null });

describe("fermentation list", () => {
  it("names numbered fermenters and leaves names alone", () => {
    expect(fermenterName("3")).toBe("Fermenter 3");
    expect(fermenterName("FV2")).toBe("FV2");
    expect(fermenterName(null)).toBe("No fermenter set");
  });
  it("gives a finish date with its range, and says when it is due", () => {
    expect(finishText(row({ finish_at: at(3), finish_early: at(2), finish_late: at(5) }), NOW)).toMatch(/^About .*26.* \(.*25.* to .*28.*\)$/);
    expect(finishText(row({ finish_at: at(0), finish_early: at(0), finish_late: at(1) }), NOW)).toMatch(/^Any time now/);
    expect(finishText(row({}), NOW)).toMatch(/^Around .*28.*before any forecast$/);
    expect(finishText(row({ status: "stalled", finish_at: null }), NOW)).toContain("stalled");
  });
  it("explains each warning with something to do", () => {
    const texts = warningTexts(row({ warnings: ["stalled", "tilt_quiet", "too_warm"] }));
    expect(texts).toHaveLength(2);
    expect(texts.every((w) => w.todo.length > 0)).toBe(true);
  });
  it("shows the daily drop in the gravity unit", () => {
    expect(formatDrop(row({}), "sg")).toBe("12 pts");
    expect(formatDrop(row({}), "plato")).toBe("2.9 °P");
    expect(formatDrop(row({ drop_24h: null }), "sg")).toBe("–");
  });
});

describe("fermentation log", () => {
  it("keeps hand readings and one device reading a day", () => {
    const log = [reading("a", -1, "tilt"), reading("b", -0.95, "tilt"), reading("c", -0.94, "manual"), reading("d", 0, "import")];
    expect(dailyLog(log).map((r) => r.id)).toEqual(["b", "c", "d"]);
  });
  it("plots the Tilt shifted to the meter", () => {
    const { gravity, temperature } = series({ readings: [reading("a", -1, "tilt"), reading("b", 0, "manual")], tilt_offset_points: -3 }, US_UNITS);
    expect(gravity.map((p) => p.v.toFixed(3))).toEqual(["1.027", "1.030"]);
    expect(temperature[0].v).toBeCloseTo(68);
  });
  it("picks round ticks", () => {
    expect(ticks(1.01, 1.06)).toEqual([1.02, 1.04, 1.06]);
    expect(ticks(64, 71)).toEqual([64, 66, 68, 70]);
  });
});

describe("Tilt log file", () => {
  const when = (...parts: [number, number, number, number, number, number]) => new Date(...parts).toISOString();

  it("reads the Tilt columns in local time, with spreadsheet or written dates", () => {
    const [group] = parseTiltLog('Timepoint,SG,Temp,Color,Beer,Comment\n46379.5,1.050,68,RED,"Porter, big",\n12/23/2026 14:05:30,1.048,68.5,RED,"Porter, big",dry hop\n');
    expect(group.name).toBe("Tilt RED · Porter, big");
    expect(group.rows[0]).toEqual({ taken_at: when(2026, 11, 23, 12, 0, 0), gravity: "1.0500", temperature_c: "20.00", device: "Tilt RED", comment: null });
    expect(group.rows[1].taken_at).toBe(when(2026, 11, 23, 14, 5, 30));
    expect(group.rows[1].comment).toBe("dry hop");
  });
  it("skips what the Tilt spreadsheet puts around the log and splits Tilts apart", () => {
    const groups = parseTiltLog("Report,,,,\n,,Timepoint,SG,Temp (°C),Color\nx,,12/23/2026 10:00,1.050,20,RED\n,,12/23/2026 10:00,1.030,18,BLUE\n,,,#DIV/0!,,\n");
    expect(groups.map((g) => [g.name, g.rows.length])).toEqual([["Tilt RED", 1], ["Tilt BLUE", 1]]);
    expect(groups[0].rows[0].temperature_c).toBe("20.00");
  });
  it("says so when it is not a Tilt log", () => {
    expect(() => parseTiltLog("name,amount\nCitra,2")).toThrow("Timepoint");
    expect(() => parseTiltLog("Timepoint,SG\n,")).toThrow("No readings");
  });
});
