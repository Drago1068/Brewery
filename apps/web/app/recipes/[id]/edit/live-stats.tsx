"use client";

import { InfoTip } from "@/app/components/info-tip";
import { StyleSlider } from "@/app/recipes/[id]/style-slider";
import { ADJUST_METRICS, justFitted, outsideStyle, type Step } from "@/lib/recipeAdjust";
import type { Preview } from "@/lib/recipeDesign";
import type { UnitSystem } from "@/lib/settings";

const LITERS_PER_GAL = 3.785411784;

/** BeerSmith's live vitals: each number on its style range, updated as you edit, with a slider to change it. */
export function LiveStats({ preview, units, busy, adjusting, lastMove, onMove }: { preview?: Preview; units: UnitSystem; busy: boolean; adjusting: boolean; lastMove?: Step; onMove: (step: Step) => Promise<void> }) {
  const outputs = preview?.outputs;
  const style = preview?.style;
  const volume = (key: string) => {
    const liters = Number(outputs?.[key]);
    if (!outputs?.[key] || !Number.isFinite(liters)) return "–";
    return units === "metric" ? `${liters.toFixed(1)} L` : `${(liters / LITERS_PER_GAL).toFixed(2)} gal`;
  };
  return (
    <section className={busy ? "live-stats updating" : "live-stats"} aria-label="Recipe numbers" aria-live="polite">
      <div className="live-grid">
        {ADJUST_METRICS.map(({ key, output }) => {
          const raw = outputs?.[output];
          return <StyleSlider key={key} metric={key} value={raw ? Number(raw) : undefined} range={preview?.style?.ranges[key]} unit="sg" busy={adjusting} onMove={(value) => onMove({ metric: key, value })} />;
        })}
        <div className="live-metric">
          <span>BU:GU<InfoTip topic="bugu" label="BU:GU" /></span>
          <strong>{outputs?.bu_gu ? Number(outputs.bu_gu).toFixed(2) : "–"}</strong>
          <small>Pre-boil {volume("pre_boil_liters")}</small>
        </div>
      </div>
      {style && !justFitted(lastMove, style.name) && outsideStyle(outputs, style.ranges) && <button type="button" className="tool-button live-fit" disabled={adjusting} onClick={() => void onMove({ metric: "fit", style: style.name })}>{adjusting ? "Working…" : `Fit recipe to ${style.name}`}</button>}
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
