"use client";

import { KeyboardEvent, PointerEvent, useEffect, useRef, useState } from "react";

import type { Units } from "@/lib/brewday";
import { series, ticks, type Dot, type FermentDetail } from "@/lib/fermenting";
import { sgToPlato } from "@/lib/gravity";
import { tempLabel } from "@/lib/process";

const LEFT = 46;
const RIGHT = 10;
const GRAVITY = { top: 24, height: 170 };
const TEMP = { top: 232, height: 76 };
const HEIGHT = 334;
const DAY = 86_400_000;

const nearest = (points: Dot[], t: number) =>
  points.reduce<Dot | null>((best, p) => (best && Math.abs(best.t - t) <= Math.abs(p.t - t) ? best : p), null);

/** Gravity with its forecast, and temperature in its own panel below on the same days. */
export function FermentationChart({ detail, units }: { detail: FermentDetail; units: Units }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [cursor, setCursor] = useState<number | null>(null);

  useEffect(() => {
    if (!box.current) return;
    const watch = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width)));
    watch.observe(box.current);
    return () => watch.disconnect();
  }, []);

  const { gravity, temperature } = series(detail, units);
  const show = (sg: string) => (units.gravity === "plato" ? sgToPlato(Number(sg)) : Number(sg));
  const last = gravity.at(-1)?.t ?? 0;
  const forecast = detail.curve.map((p) => ({ t: Date.parse(p.at), v: show(p.gravity) })).filter((p) => p.t >= last);
  const all = [...gravity, ...temperature];
  if (all.length < 2) return null;

  const t0 = Math.min(Date.parse(detail.pitched_at ?? "") || Infinity, ...all.map((p) => p.t));
  const t1 = Math.max(...all.map((p) => p.t), ...forecast.map((p) => p.t), t0 + DAY);
  const goal = detail.expected_fg && detail.status !== "finished" ? show(detail.expected_fg) : null;
  const plot = Math.max(width - LEFT - RIGHT, 1);
  const x = (t: number) => LEFT + ((t - t0) / (t1 - t0)) * plot;
  const scale = (values: number[], panel: typeof GRAVITY, pad: number) => {
    const [lo, hi] = [Math.min(...values) - pad, Math.max(...values) + pad];
    return { lo, hi, y: (v: number) => panel.top + panel.height * (1 - (v - lo) / (hi - lo)) };
  };
  const plato = units.gravity === "plato";
  const g = scale([...gravity, ...forecast].map((p) => p.v).concat(goal ?? []), GRAVITY, plato ? 0.5 : 0.002);
  const c = scale(temperature.map((p) => p.v), TEMP, 1);
  const line = (points: Dot[], y: (v: number) => number) => points.map((p) => `${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");
  const gravityText = (v: number) => (plato ? `${v.toFixed(1)} °P` : v.toFixed(3));

  const span = (t1 - t0) / DAY;
  const every = [1, 2, 3, 5, 7, 14, 30].find((n) => (span / n) * 34 <= plot) ?? 60;
  const days: number[] = [];
  for (let n = 0; n <= span; n += every) days.push(n);

  const range = detail.finish_early && detail.finish_late ? [Date.parse(detail.finish_early), Date.parse(detail.finish_late)] : null;
  const stops = [...new Set([...all, ...forecast].map((p) => p.t))].sort((a, b) => a - b);
  const move = (event: PointerEvent<SVGSVGElement>) => {
    const left = event.currentTarget.getBoundingClientRect().left;
    const t = t0 + ((event.clientX - left - LEFT) / plot) * (t1 - t0);
    setCursor(stops.reduce((best, s) => (Math.abs(s - t) < Math.abs(best - t) ? s : best), stops[0]));
  };
  const key = (event: KeyboardEvent) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const from = cursor === null ? stops.length - 1 : stops.indexOf(cursor) + step;
    setCursor(stops[Math.min(Math.max(from, 0), stops.length - 1)]);
  };

  const measured = cursor !== null && cursor <= last ? nearest(gravity, cursor) : null;
  const predicted = cursor !== null && cursor > last ? nearest(forecast, cursor) : null;
  const warmth = cursor !== null && temperature.length && cursor <= temperature[temperature.length - 1].t ? nearest(temperature, cursor) : null;

  return (
    <div className="ferment-chart" ref={box}>
      {width > 0 && (
        <svg
          width={width} height={HEIGHT} role="img" tabIndex={0}
          aria-label="Gravity and forecast above, temperature below, by day since the yeast went in. Every reading is in the log table."
          onPointerMove={move} onPointerDown={move} onPointerLeave={() => setCursor(null)} onKeyDown={key} onBlur={() => setCursor(null)}
        >
          {range && <rect className="finish-band" x={x(range[0])} width={Math.max(x(Math.min(range[1], t1)) - x(range[0]), 2)} y={GRAVITY.top} height={GRAVITY.height} />}
          <text x={0} y={12} className="panel-title">Gravity{plato ? " °P" : ""}</text>
          {ticks(g.lo, g.hi).map((v) => (
            <g key={v}><line x1={LEFT} x2={width - RIGHT} y1={g.y(v)} y2={g.y(v)} className="grid" /><text x={LEFT - 6} y={g.y(v) + 4} textAnchor="end">{plato ? v : v.toFixed(3)}</text></g>
          ))}
          {goal !== null && (
            <g><line x1={LEFT} x2={width - RIGHT} y1={g.y(goal)} y2={g.y(goal)} className="goal" /><text x={LEFT + 4} y={g.y(goal) - 5}>Expected finish {gravityText(goal)}</text></g>
          )}
          {forecast.length > 1 && <polyline points={line([...(gravity.length ? [gravity[gravity.length - 1]] : []), ...forecast], g.y)} className="forecast-line" />}
          <polyline points={line(gravity, g.y)} className="reading-line" />
          {gravity.length <= 40 && gravity.map((p) => <circle key={p.t} cx={x(p.t)} cy={g.y(p.v)} r={4} className="reading-dot" />)}
          {temperature.length > 0 && (
            <>
              <text x={0} y={TEMP.top - 12} className="panel-title">Temperature {tempLabel(units.temps)}</text>
              {ticks(c.lo, c.hi, 3).map((v) => (
                <g key={v}><line x1={LEFT} x2={width - RIGHT} y1={c.y(v)} y2={c.y(v)} className="grid" /><text x={LEFT - 6} y={c.y(v) + 4} textAnchor="end">{v}</text></g>
              ))}
              <polyline points={line(temperature, c.y)} className="reading-line" />
              {temperature.length <= 40 && temperature.map((p) => <circle key={p.t} cx={x(p.t)} cy={c.y(p.v)} r={4} className="reading-dot" />)}
            </>
          )}
          {days.map((n) => <text key={n} x={x(t0 + n * DAY)} y={HEIGHT - 6} textAnchor="middle">{n === 0 ? "Day 0" : n}</text>)}
          {cursor !== null && <line x1={x(cursor)} x2={x(cursor)} y1={GRAVITY.top} y2={TEMP.top + TEMP.height} className="crosshair" />}
        </svg>
      )}
      <p className="ferment-readout" aria-live="polite">
        {cursor === null ? (
          <><span className="key solid" /> Readings {forecast.length > 1 && <><span className="key dashed" /> Forecast </>}{range && <><span className="key band" /> Likely finish</>}</>
        ) : (
          <>
            {measured && <><strong>{gravityText(measured.v)}</strong> </>}
            {predicted && <><strong>{gravityText(predicted.v)}</strong> forecast </>}
            {warmth && <><strong>{warmth.v.toFixed(1)}{tempLabel(units.temps)}</strong> </>}
            {new Date(cursor).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}
          </>
        )}
      </p>
    </div>
  );
}
