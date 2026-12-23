"use client";

import Link from "next/link";
import { useState } from "react";

import { InfoTip } from "@/app/components/info-tip";
import { clientStorage, loadUnits } from "@/lib/settings";
import { abv, brixToSg, dilution, hydrometerCorrection, num, refractometerFg } from "@/lib/tools";

const sg = (value: number | undefined) => (value === undefined || !Number.isFinite(value) ? "–" : value.toFixed(3));
const fixed = (value: number | undefined, places = 1) => (value === undefined || !Number.isFinite(value) ? "–" : value.toFixed(places));

function Field({ label, value, onChange, placeholder }: { label: string; value: string; onChange: (v: string) => void; placeholder?: string }) {
  return <label>{label}<input inputMode="decimal" value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} /></label>;
}

/** BeerSmith's brewing tools that come up on brew day, on one phone-friendly page. */
export default function Tools() {
  const [units] = useState(() => loadUnits(clientStorage()));
  const metric = units === "metric";
  const [refr, setRefr] = useState({ ob: "", fb: "", wcf: "1.04" });
  const [hydro, setHydro] = useState({ reading: "", temp: "", cal: metric ? "15.6" : "60" });
  const [gravity, setGravity] = useState({ og: "", fg: "" });
  const [dil, setDil] = useState({ volume: "", current: "", target: "" });

  const wcf = num(refr.wcf) ?? 1.04;
  const ob = num(refr.ob);
  const fb = num(refr.fb);
  const refrOg = ob === undefined ? undefined : brixToSg(ob, wcf);
  const refrFg = ob === undefined || fb === undefined ? undefined : refractometerFg(ob, fb, wcf);
  const refrAbv = refrOg !== undefined && refrFg !== undefined ? abv(refrOg, refrFg) : undefined;

  const toF = (text: string) => {
    const value = num(text);
    return value === undefined ? undefined : metric ? value * 1.8 + 32 : value;
  };
  const reading = num(hydro.reading);
  const sampleF = toF(hydro.temp);
  const calF = toF(hydro.cal);
  const corrected = reading !== undefined && sampleF !== undefined && calF !== undefined ? hydrometerCorrection(reading, sampleF, calF) : undefined;

  const og = num(gravity.og);
  const fg = num(gravity.fg);
  const abvResult = og !== undefined && fg !== undefined ? abv(og, fg) : undefined;

  const volume = num(dil.volume);
  const current = num(dil.current);
  const target = num(dil.target);
  const dilResult = volume && current && target && target > 1 && current > 1 ? dilution(volume, current, target) : undefined;
  const volUnit = metric ? "L" : "gal";
  const tempUnit = metric ? "°C" : "°F";

  return (
    <div className="page-shell compact-page tools-page">
      <div className="list-head"><h1>Brewing tools</h1><Link className="tool-button" href="/">Recipes</Link></div>
      <div className="tools-grid">
        <section className="card compact-card tool-card" aria-label="Refractometer">
          <h2>Refractometer <InfoTip topic="refractometer" label="refractometer" /></h2>
          <div className="tool-fields">
            <Field label="Original °Bx" value={refr.ob} onChange={(v) => setRefr({ ...refr, ob: v })} placeholder="13.0" />
            <Field label="Current °Bx" value={refr.fb} onChange={(v) => setRefr({ ...refr, fb: v })} placeholder="6.5" />
            <Field label="Wort correction" value={refr.wcf} onChange={(v) => setRefr({ ...refr, wcf: v })} />
          </div>
          <dl className="tool-results">
            <div><dt>OG</dt><dd>{sg(refrOg)}</dd></div>
            <div><dt>Current FG</dt><dd>{sg(refrFg)}</dd></div>
            <div><dt>ABV</dt><dd>{fixed(refrAbv?.simple)}%</dd></div>
          </dl>
          <p className="small muted">The FG uses Terrill&apos;s formula, because alcohol throws off a plain Brix reading.</p>
        </section>

        <section className="card compact-card tool-card" aria-label="Hydrometer temperature">
          <h2>Hydrometer temperature <InfoTip topic="hydrometer" label="hydrometer temperature" /></h2>
          <div className="tool-fields">
            <Field label="Reading" value={hydro.reading} onChange={(v) => setHydro({ ...hydro, reading: v })} placeholder="1.050" />
            <Field label={`Sample ${tempUnit}`} value={hydro.temp} onChange={(v) => setHydro({ ...hydro, temp: v })} placeholder={metric ? "38" : "100"} />
            <Field label={`Calibrated ${tempUnit}`} value={hydro.cal} onChange={(v) => setHydro({ ...hydro, cal: v })} />
          </div>
          <dl className="tool-results"><div><dt>Corrected</dt><dd>{sg(corrected)}</dd></div></dl>
        </section>

        <section className="card compact-card tool-card" aria-label="Alcohol">
          <h2>Alcohol and attenuation <InfoTip topic="alcohol" label="alcohol and attenuation" /></h2>
          <div className="tool-fields">
            <Field label="OG" value={gravity.og} onChange={(v) => setGravity({ ...gravity, og: v })} placeholder="1.050" />
            <Field label="FG" value={gravity.fg} onChange={(v) => setGravity({ ...gravity, fg: v })} placeholder="1.010" />
          </div>
          <dl className="tool-results">
            <div><dt>ABV</dt><dd>{fixed(abvResult?.simple)}%</dd></div>
            <div><dt>ABV (strong beer)</dt><dd>{fixed(abvResult?.alternate)}%</dd></div>
            <div><dt>Attenuation</dt><dd>{fixed(abvResult?.attenuation, 0)}%</dd></div>
          </dl>
        </section>

        <section className="card compact-card tool-card" aria-label="Dilution and boil-off">
          <h2>Hit your gravity <InfoTip topic="dilution" label="hit your gravity" /></h2>
          <div className="tool-fields">
            <Field label={`Wort (${volUnit})`} value={dil.volume} onChange={(v) => setDil({ ...dil, volume: v })} placeholder={metric ? "45" : "12"} />
            <Field label="Measured SG" value={dil.current} onChange={(v) => setDil({ ...dil, current: v })} placeholder="1.058" />
            <Field label="Target SG" value={dil.target} onChange={(v) => setDil({ ...dil, target: v })} placeholder="1.052" />
          </div>
          <dl className="tool-results">
            <div><dt>{dilResult && dilResult.change < 0 ? "Boil off" : "Add water"}</dt><dd>{dilResult ? `${Math.abs(dilResult.change).toFixed(2)} ${volUnit}` : "–"}</dd></div>
            <div><dt>Final volume</dt><dd>{dilResult ? `${dilResult.finalVolume.toFixed(2)} ${volUnit}` : "–"}</dd></div>
          </dl>
        </section>
      </div>
    </div>
  );
}
