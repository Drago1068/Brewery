import type { GravityUnit } from "@/lib/gravity";
import { pvaDisplay, type PlannedVsActual } from "@/lib/lab";
import { InfoTip } from "@/app/components/info-tip";

const STATUS: Record<string, string> = { ok: "On plan", warn: "A bit off", off: "Off plan", missing: "Not measured" };

/** The recipe's calculated numbers against this batch's measurements. */
export function PlannedVsActualCard({ data, gravityUnit }: { data: PlannedVsActual; gravityUnit: GravityUnit }) {
  const efficiency = data.efficiency;
  const implied = efficiency ? Number(efficiency.implied_percent) : null;
  const setting = efficiency ? Number(efficiency.setting_percent) : null;
  return (
    <section className="card" aria-labelledby="pva-heading">
      <div className="section-heading"><div><div className="eyebrow">Brew day result</div><h2 id="pva-heading">Planned vs actual <InfoTip topic="plannedVsActual" label="planned vs actual" /></h2></div></div>
      <div className="availability-table pva-table">
        <div className="pva-head"><span /><span>Planned</span><span>Actual</span><span>Difference</span><span /></div>
        {data.rows.map((row) => {
          const shown = pvaDisplay(row, gravityUnit);
          return (
            <div key={row.metric}>
              <strong>{shown.label}</strong>
              <span>{shown.planned}</span>
              <span>{shown.actual}</span>
              <span>{shown.difference}</span>
              <span className={`pva-status ${row.status}`}>{STATUS[row.status]}</span>
            </div>
          );
        })}
      </div>
      {implied !== null && setting !== null && efficiency?.plausible && (
        <p className="pva-efficiency">
          These measurements imply <strong>{implied.toFixed(0)}% brewhouse efficiency</strong>; the equipment profile is set to {setting.toFixed(0)}%.
          {efficiency.volume_assumed && " (No fermenter volume was logged, so this assumes the planned volume.)"}
          {Math.abs(implied - setting) >= 3 && ` If batches keep landing near ${implied.toFixed(0)}%, set the profile to that so recipes hit their OG.`}
        </p>
      )}
      {implied !== null && efficiency && !efficiency.plausible && (
        <p className="pva-efficiency">These numbers imply {implied.toFixed(0)}% efficiency, which can&apos;t be right. Check the fermenter volume and OG for this batch, and that it was brewed from this version of the recipe.</p>
      )}
    </section>
  );
}
