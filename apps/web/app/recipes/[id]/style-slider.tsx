"use client";

import { useEffect, useState } from "react";

import { InfoTip } from "@/app/components/info-tip";
import { SrmSwatch } from "@/app/components/srm-swatch";
import { formatStyleRange, type StyleName } from "@/lib/aiReview";
import type { GravityUnit } from "@/lib/gravity";
import { statusLabel } from "@/lib/recipe";
import { ADJUST_METRICS, formatMetric, sliderSpan, type AdjustMetric } from "@/lib/recipeAdjust";
import { rangeMark } from "@/lib/recipeDesign";

/** One recipe number on its style range. Dragging shows the new number at once; `onMove`
 * is called when the thumb has rested a moment. Without `onMove` it only shows. */
export function StyleSlider({ metric, value, range, unit, busy, onMove }: {
  metric: AdjustMetric;
  value: number | undefined;
  range: [string | null, string | null] | undefined;
  unit: GravityUnit;
  busy: boolean;
  onMove?: (value: string) => Promise<void>;
}) {
  const [dragged, setDragged] = useState<string>();
  const { label } = ADJUST_METRICS.find((item) => item.key === metric)!;

  useEffect(() => {
    if (dragged === undefined || busy || !onMove) return;
    const timer = window.setTimeout(() => {
      void onMove(dragged).finally(() => setDragged((current) => (current === dragged ? undefined : current)));
    }, 300);
    return () => window.clearTimeout(timer);
  }, [dragged, busy, onMove]);

  const shown = dragged === undefined ? value : Number(dragged);
  const mark = rangeMark(shown, range);
  const span = value === undefined ? undefined : sliderSpan(metric, value, range);
  return (
    <div className={`style-slider ${mark.status}`}>
      <span>{label}<InfoTip topic={metric} label={label} /></span>
      <strong>{metric === "srm" && shown !== undefined && <SrmSwatch srm={shown} size={16} />}{shown === undefined ? "–" : formatMetric(metric, shown, unit)}</strong>
      {span && shown !== undefined && (
        <div className="slider-track">
          <div className="slider-rail">{span.band && <i style={{ left: `${span.band.left}%`, width: `${span.band.width}%` }} />}</div>
          <input
            type="range"
            aria-label={`Set ${label}`}
            aria-valuetext={`${formatMetric(metric, shown, unit)}${mark.status === "none" ? "" : `, ${statusLabel(mark.status).toLowerCase()}`}`}
            min={span.min}
            max={span.max}
            step={span.step}
            value={shown}
            disabled={!onMove}
            onChange={(event) => setDragged(event.target.value)}
          />
        </div>
      )}
      {mark.status !== "none" && <small>{formatStyleRange(metric, range, unit)}{mark.status !== "ok" && <b> {statusLabel(mark.status)}</b>}</small>}
    </div>
  );
}

/** BJCP styles by category, for a select. A style that is not in the list stays pickable. */
export function StyleOptions({ styles, current }: { styles: StyleName[]; current?: string }) {
  const categories = [...new Set(styles.map((item) => item.category))];
  return (
    <>
      {current && !styles.some((item) => item.name === current) && <option value={current}>{current}</option>}
      {categories.map((category) => (
        <optgroup key={category} label={category}>
          {styles.filter((item) => item.category === category).map((item) => <option key={item.code + item.name} value={item.name}>{item.name}</option>)}
        </optgroup>
      ))}
    </>
  );
}
