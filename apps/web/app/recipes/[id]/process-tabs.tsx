"use client";

import Link from "next/link";

import { InfoTip } from "@/app/components/info-tip";

import {
  CARBONATION_METHODS,
  DEFAULT_CARBONATION,
  DEFAULT_STARTER,
  IONS,
  PRIMERS,
  cToF,
  formatTemp,
  kegPsi,
  pitchPlan,
  primingGrams,
  saltAdditions,
  starterDme,
  sulfateChloride,
  totalDays,
  type Ions,
  type Process,
} from "@/lib/process";
import { formatVolume } from "@/lib/recipe";
import type { UnitSystem } from "@/lib/settings";

type Props = { process: Process; calc: Record<string, string>; batchLiters: number; editHref: string; units: UnitSystem; temps?: UnitSystem };

const LITERS_PER_GAL = 3.785411784;
const num = (value: unknown) => (value === null || value === undefined || value === "" ? NaN : Number(value));
const grams = (g: number, units: UnitSystem) => (units === "metric" || g < 28.35 ? `${g.toFixed(g < 10 ? 1 : 0)} g` : `${(g / 28.349523125).toFixed(1)} oz (${g.toFixed(0)} g)`);
const smallVolume = (liters: number, units: UnitSystem) => (units === "metric" ? `${liters.toFixed(2)} L` : `${(liters / LITERS_PER_GAL).toFixed(2)} gal`);

function NotSet({ what, editHref }: { what: string; editHref: string }) {
  return <p className="muted process-empty">No {what} saved for this version. <Link href={editHref}>Edit</Link> to add one{what === "yeast starter" ? " (Edit > Yeast starter and pitch rate > Make a yeast starter)" : what === "water profile" ? " (Edit > Water profile and salts)" : ""}; the numbers below use common defaults.</p>;
}

export function MashTab({ process, calc, editHref, units }: Props) {
  const steps = process.mash.steps;
  return (
    <section className="card compact-card process-card" aria-label="Mash">
      <dl className="spec-list">
        <div><dt>Equipment<InfoTip topic="equipment" label="equipment" /></dt><dd>{process.equipment ? <Link href="/equipment">{process.equipment.name}</Link> : "None"}</dd></div>
        <div><dt>Efficiency<InfoTip topic="efficiency" label="efficiency" /></dt><dd>{calc.brewhouse_efficiency_assumption ? `${(Number(calc.brewhouse_efficiency_assumption) * 100).toFixed(0)}%` : "–"}</dd></div>
        <div><dt>Mash pH target<InfoTip topic="mashPh" label="mash ph target" /></dt><dd>{process.mash.ph ?? "Not set"}</dd></div>
        <div><dt>Strike water<InfoTip topic="strike" label="strike water" /></dt><dd>{formatVolume(calc.strike_liters, units)} at {formatTemp(calc.strike_temperature_c, units)}</dd></div>
        <div><dt>Sparge water<InfoTip topic="sparge" label="sparge water" /></dt><dd>{formatVolume(calc.sparge_liters, units)}</dd></div>
        <div><dt>Pre-boil<InfoTip topic="preBoil" label="pre-boil" /></dt><dd>{formatVolume(calc.pre_boil_liters, units)}</dd></div>
      </dl>
      <h3 className="process-heading">Mash steps <InfoTip topic="mash" label="mash" /></h3>
      {steps.length === 0 ? (
        <NotSet what="mash schedule" editHref={editHref} />
      ) : (
        <div className="process-table" role="table" aria-label="Mash steps">
          {steps.map((step, index) => (
            <div role="row" key={`${step.name}-${index}`}>
              <strong>{step.name}</strong>
              <span>{formatTemp(step.temperature_c, units)}</span>
              <span>{step.minutes ?? "–"} min</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export function FermentTab({ process, batchLiters, editHref, units, temps = units }: Props) {
  const fermentation = process.fermentation;
  const carbonation = process.carbonation ?? { ...DEFAULT_CARBONATION, volumes: process.target_carbonation_volumes ?? DEFAULT_CARBONATION.volumes };
  const volumes = num(carbonation.volumes);
  const tempF = cToF(num(carbonation.temperature_c));
  const method = CARBONATION_METHODS.find((m) => m.key === carbonation.method)?.label ?? carbonation.method;
  const primer = PRIMERS.find((p) => p.key === (carbonation.primer ?? "corn_sugar"))!;
  return (
    <section className="card compact-card process-card" aria-label="Fermentation and carbonation">
      <h3 className="process-heading">Fermentation{fermentation?.profile ? ` · ${fermentation.profile}` : ""} <InfoTip topic="fermentation" label="fermentation" /></h3>
      {!fermentation || fermentation.steps.length === 0 ? (
        <NotSet what="fermentation schedule" editHref={editHref} />
      ) : (
        <div className="process-table" role="table" aria-label="Fermentation steps">
          {fermentation.steps.map((step, index) => (
            <div role="row" key={`${step.name}-${index}`}>
              <strong>{step.name}</strong>
              <span>{formatTemp(step.temperature_c, temps)}{step.end_temperature_c ? ` → ${formatTemp(step.end_temperature_c, temps)}` : ""}</span>
              <span>{Number(step.days)} days</span>
            </div>
          ))}
          <div role="row" className="process-total"><strong>Grain to glass</strong><span /><span>{totalDays(fermentation)} days</span></div>
        </div>
      )}
      <h3 className="process-heading">Carbonation <InfoTip topic="carbonation" label="carbonation" /></h3>
      {!process.carbonation && <NotSet what="carbonation plan" editHref={editHref} />}
      <dl className="spec-list">
        <div><dt>Method</dt><dd>{method}</dd></div>
        <div><dt>Target</dt><dd>{Number.isFinite(volumes) ? `${volumes.toFixed(1)} vols CO₂` : "–"}</dd></div>
        {carbonation.method === "keg" ? (
          <>
            <div><dt>Beer temperature</dt><dd>{formatTemp(carbonation.temperature_c, temps)}</dd></div>
            <div><dt>Regulator<InfoTip topic="regulator" label="regulator" /></dt><dd>{Number.isFinite(volumes) ? `${kegPsi(volumes, tempF).toFixed(1)} psi` : "–"}</dd></div>
          </>
        ) : (
          <>
            <div><dt>Warmest beer temp</dt><dd>{formatTemp(carbonation.temperature_c, temps)}</dd></div>
            <div><dt>{primer.label}<InfoTip topic="priming" label="priming sugar" /></dt><dd>{Number.isFinite(volumes) && batchLiters ? grams(primingGrams(batchLiters, volumes, tempF, primer.key), units) : "–"}</dd></div>
          </>
        )}
      </dl>
    </section>
  );
}

export function YeastTab({ process, calc, batchLiters, editHref, units }: Props) {
  const starter = process.yeast_starter ?? DEFAULT_STARTER;
  const og = num(calc.og);
  if (!batchLiters || !Number.isFinite(og)) {
    return <section className="card compact-card process-card"><p className="muted">Needs a batch size and calculated OG first.</p></section>;
  }
  const plan = pitchPlan(starter, batchLiters, og);
  const enough = plan.total >= plan.needed;
  return (
    <section className="card compact-card process-card" aria-label="Yeast and starter">
      <h3 className="process-heading">Yeast and starter <InfoTip topic="starter" label="yeast starter" /></h3>
      {!process.yeast_starter && <NotSet what="yeast starter" editHref={editHref} />}
      <dl className="spec-list">
        <div><dt>Pitch rate<InfoTip topic="pitchRate" label="pitch rate" /></dt><dd>{starter.pitch_rate} M cells/mL/°P</dd></div>
        <div><dt>Cells needed</dt><dd>{plan.needed.toFixed(0)} B</dd></div>
        <div><dt>Yeast</dt><dd>{starter.packs} × {starter.yeast_form === "dry" ? "dry" : "liquid"} pack, {starter.cells_per_pack_billion} B</dd></div>
        <div><dt>Viability<InfoTip topic="viability" label="viability" /></dt><dd>{(plan.viability * 100).toFixed(0)}%{starter.package_date ? ` (made ${starter.package_date})` : ""}</dd></div>
        <div><dt>From packs</dt><dd>{plan.packCells.toFixed(0)} B</dd></div>
        {starter.use_starter && (
          <>
            <div><dt>Starter</dt><dd>{smallVolume(Number(starter.starter_liters), units)} at {Number(starter.starter_gravity).toFixed(3)}{starter.stir_plate ? ", stir plate" : ", shaken"}</dd></div>
            <div><dt>Starter DME</dt><dd>{grams(starterDme(Number(starter.starter_liters), Number(starter.starter_gravity)), units)}</dd></div>
            <div><dt>Grown in starter</dt><dd>{plan.grown.toFixed(0)} B</dd></div>
          </>
        )}
        <div><dt>Total pitched</dt><dd className={enough ? "ok-text" : "warn-text"}>{plan.total.toFixed(0)} B ({((plan.total / plan.needed) * 100).toFixed(0)}%)</dd></div>
      </dl>
      {!enough && plan.suggestLiters !== null && (
        <p className="process-advice">Short on cells: a {smallVolume(plan.suggestLiters, units)} starter{starter.stir_plate ? " on a stir plate" : ""} ({grams(starterDme(plan.suggestLiters, Number(starter.starter_gravity) || 1.036), units)} DME) gets you there, or add another pack.</p>
      )}
      {!enough && starter.yeast_form === "dry" && <p className="process-advice">Short on cells: add {Math.ceil((plan.needed - plan.total) / (Number(starter.cells_per_pack_billion) || 200))} more dry pack(s).</p>}
      <p className="muted process-note">Liquid viability drops about 0.7% a day from the package date; starter growth uses Braukaiser&apos;s stir-plate model (half that if shaken).</p>
    </section>
  );
}

export function WaterTab({ process, calc, batchLiters, editHref, units }: Props) {
  const water = process.water;
  if (!water) return <section className="card compact-card process-card" aria-label="Water"><NotSet what="water profile" editHref={editHref} /></section>;
  const liters = num(calc.total_liquor_liters) || batchLiters;
  const source: Ions = water.source ?? {};
  const hasTarget = IONS.some(({ key }) => water.target[key] !== null && water.target[key] !== undefined && water.target[key] !== "");
  const plan = hasTarget ? saltAdditions(source, water.target, liters) : null;
  const ratio = (ions: Ions) => {
    const value = sulfateChloride(ions);
    return value === null ? "–" : value.toFixed(1);
  };
  const cell = (value: unknown) => (value === null || value === undefined || value === "" ? "–" : Number(value).toFixed(0));
  return (
    <section className="card compact-card process-card" aria-label="Water">
      <div className="water-table" role="table" aria-label="Water profile (ppm)">
        <div role="row" className="water-head"><span>ppm</span>{IONS.map((ion) => <span key={ion.key}>{ion.label}</span>)}<span>SO₄:Cl</span></div>
        <div role="row"><strong>{water.source_name ?? "Source"}</strong>{IONS.map((ion) => <span key={ion.key}>{cell(source[ion.key])}</span>)}<span>{ratio(source)}</span></div>
        <div role="row"><strong>{water.profile_name ?? "Target"}</strong>{IONS.map((ion) => <span key={ion.key}>{cell(water.target[ion.key])}</span>)}<span>{ratio(water.target)}</span></div>
        {plan && <div role="row" className="water-result"><strong>With salts</strong>{IONS.map((ion) => <span key={ion.key}>{cell(plan.result[ion.key])}</span>)}<span>{ratio(plan.result)}</span></div>}
      </div>
      {plan && (
        <>
          <h3 className="process-heading">Salts for {formatVolume(liters, units)} of water <InfoTip topic="salts" label="salts" /></h3>
          {plan.salts.length === 0 ? <p className="muted">Your source water already matches the target.</p> : (
            <div className="process-table" role="table" aria-label="Salt additions">
              {plan.salts.map((salt) => <div role="row" key={salt.key}><strong>{salt.label}</strong><span /><span>{salt.grams.toFixed(1)} g</span></div>)}
            </div>
          )}
          <p className="muted process-note">Split between mash and sparge water by volume. Bicarbonate is not adjusted here; use acid to hit the mash pH.</p>
        </>
      )}
    </section>
  );
}
