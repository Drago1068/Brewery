import Link from "next/link";

import { formatStyleRange } from "@/lib/aiReview";
import type { GravityUnit } from "@/lib/gravity";
import { statusLabel, type Checks } from "@/lib/recipe";
import { METRIC_LABEL, STEP_LABEL, type AdjustMetric, type Direction } from "@/lib/recipeAdjust";
import { rangeMark } from "@/lib/recipeDesign";

/** Minus and plus on the saved recipe: opens the editor with that step made, nothing saved yet. */
export function AdjustLinks({ versionId, metric }: { versionId: string; metric: AdjustMetric }) {
  const href = (direction: Direction) => `/recipes/${versionId}/edit?adjust=${metric}:${direction}`;
  return (
    <div className="adjust-buttons">
      <Link href={href("down")} aria-label={`Lower ${METRIC_LABEL[metric]} by ${STEP_LABEL[metric]}`}>−</Link>
      <Link href={href("up")} aria-label={`Raise ${METRIC_LABEL[metric]} by ${STEP_LABEL[metric]}`}>+</Link>
    </div>
  );
}

/** Where one recipe number sits in its BJCP style range: bar, range, and High or Low in words. */
export function StyleVital({ metric, value, checks, unit }: { metric: AdjustMetric; value: string | undefined; checks: Checks; unit: GravityUnit }) {
  const range = checks.style?.ranges?.[metric];
  const mark = rangeMark(value === undefined ? undefined : Number(value), range);
  if (mark.status === "none") return null;
  return (
    <>
      <div className="range-bar" aria-hidden="true">
        <i className="range-band" style={{ left: `${mark.left}%`, width: `${mark.width}%` }} />
        <i className="range-marker" style={{ left: `${mark.marker}%` }} />
      </div>
      <small className={`style-range ${mark.status}`}>{formatStyleRange(metric, range, unit)}{mark.status !== "ok" && <b> {statusLabel(mark.status)}</b>}</small>
    </>
  );
}
