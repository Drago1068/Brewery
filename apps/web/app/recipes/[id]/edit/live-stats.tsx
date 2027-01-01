"use client";

import { InfoTip } from "@/app/components/info-tip";
import { SrmSwatch } from "@/app/components/srm-swatch";
import { formatRange, rangeMark, type Preview } from "@/lib/recipeDesign";
import { METRIC_LABEL, STEP_LABEL, type AdjustMetric, type Direction } from "@/lib/recipeAdjust";
import type { UnitSystem } from "@/lib/settings";

const METRICS = [
  { key: "og", output: "og", label: "OG", places: 3, info: "og" },
  { key: "fg", output: "fg_estimate", label: "FG", places: 3, info: "fg" },
  { key: "abv", output: "abv_percent_estimate", label: "ABV %", places: 1, info: "abv" },
  { key: "ibu", output: "ibu_estimate", label: "IBU", places: 0, info: "ibu" },
  { key: "srm", output: "color_srm_estimate", label: "SRM", places: 1, info: "srm" },
] as const;

const LITERS_PER_GAL = 3.785411784;

/** BeerSmith's live vitals: each number on its style range bar, updated as you edit. */
export function LiveStats({ preview, units, busy, adjusting, onAdjust }: { preview?: Preview; units: UnitSystem; busy: boolean; adjusting: boolean; onAdjust: (metric: AdjustMetric, direction: Direction) => void }) {
  const outputs = preview?.outputs;
  const ranges = preview?.style?.ranges;
  const volume = (key: string) => {
    const liters = Number(outputs?.[key]);
    if (!outputs?.[key] || !Number.isFinite(liters)) return "–";
    return units === "metric" ? `${liters.toFixed(1)} L` : `${(liters / LITERS_PER_GAL).toFixed(2)} gal`;
  };
  return (
    <section className={busy ? "live-stats updating" : "live-stats"} aria-label="Recipe numbers" aria-live="polite">
      <div className="live-grid">
        {METRICS.map((metric) => {
          const raw = outputs?.[metric.output];
          const value = raw === null || raw === undefined ? undefined : Number(raw);
          const mark = rangeMark(value, ranges?.[metric.key]);
          return (
            <div key={metric.key} className={`live-metric ${mark.status}`}>
              <span>{metric.label}<InfoTip topic={metric.info} label={metric.label} /></span>
              <strong>
                {value === undefined ? "–" : value.toFixed(metric.places)}
                {metric.key === "srm" && value !== undefined && <SrmSwatch srm={value} size={16} />}
              </strong>
              {mark.status !== "none" && (
                <div className="range-bar" title={`Style ${formatRange(metric.key, ranges?.[metric.key])}`}>
                  <i className="range-band" style={{ left: `${mark.left}%`, width: `${mark.width}%` }} />
                  <i className="range-marker" style={{ left: `${mark.marker}%` }} />
                </div>
              )}
              {ranges && <small>{formatRange(metric.key, ranges[metric.key])}</small>}
              <div className="adjust-buttons">
                <button type="button" aria-label={`Lower ${METRIC_LABEL[metric.key]} by ${STEP_LABEL[metric.key]}`} disabled={adjusting || value === undefined} onClick={() => onAdjust(metric.key, "down")}>−</button>
                <button type="button" aria-label={`Raise ${METRIC_LABEL[metric.key]} by ${STEP_LABEL[metric.key]}`} disabled={adjusting || value === undefined} onClick={() => onAdjust(metric.key, "up")}>+</button>
              </div>
            </div>
          );
        })}
        <div className="live-metric">
          <span>BU:GU<InfoTip topic="bugu" label="BU:GU" /></span>
          <strong>{outputs?.bu_gu ? Number(outputs.bu_gu).toFixed(2) : "–"}</strong>
          <small>Pre-boil {volume("pre_boil_liters")}</small>
        </div>
      </div>
      <p className="small muted live-note">
        {preview?.message
          ? preview.message
          : preview?.style
            ? `${preview.style.name} (${preview.style.code ?? ""} ${preview.style.guide}${preview.style.source === "built-in" ? "" : ", your styles"}). Green = inside the style.`
            : "Pick a BJCP style to see its ranges."}
        {outputs && ` Strike ${volume("strike_liters")}, sparge ${volume("sparge_liters")}.`}
      </p>
    </section>
  );
}
