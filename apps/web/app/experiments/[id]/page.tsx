"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { QaResultBadge } from "@/app/components/qa-result";
import { ApiError, apiFetch } from "@/lib/api";
import { compareRows } from "@/lib/compare";
import { DECISION_LABEL, STATUS_LABEL, checkText, nextStep, type Arm, type Decision, type ExperimentDetail } from "@/lib/experiments";
import { loadGravityUnit } from "@/lib/gravity";
import { type Batch } from "@/lib/lab";
import type { QaPanel } from "@/lib/qa";
import { clientStorage, loadTempUnit, loadUnits } from "@/lib/settings";

const STAGE: Record<string, string> = { brewing: "Not in the fermenter yet", fermenting: "Fermenting", finished: "Ready to package", packaged: "Packaged" };
const CHECK_STATUS = { ok: "Same", warn: "Differs", missing: "Unknown" } as const;
const NAMES: Record<Arm, string> = { control: "A · as is", variant: "B · changed" };

/** One experiment from plan to decision. */
export default function ExperimentPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [data, setData] = useState<ExperimentDetail>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [peek, setPeek] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [decision, setDecision] = useState<Decision>();
  const [conclusion, setConclusion] = useState("");
  const [makeCurrent, setMakeCurrent] = useState(true);
  const [settings] = useState(() => {
    const storage = clientStorage();
    return { gravity: loadGravityUnit(storage), units: loadUnits(storage), temps: loadTempUnit(storage) };
  });

  const show = useCallback((loaded: ExperimentDetail) => {
    setData(loaded);
    setDecision(loaded.decision ?? loaded.verdict?.suggestion ?? undefined);
    setConclusion(loaded.conclusion ?? "");
  }, []);

  useEffect(() => {
    apiFetch<ExperimentDetail>(`/lab/experiments/${id}`)
      .then(show)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError(reason instanceof ApiError && reason.status === 404 ? "This experiment no longer exists." : "Could not load the experiment.");
      });
  }, [id, router, show]);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!data) return <div className="page-shell compact-page">{error ? <><div className="alert error" role="alert">{error}</div><Link href="/experiments">All experiments</Link></> : <p className="muted">Loading the experiment…</p>}</div>;

  const next = nextStep(data);
  const sides: Arm[] = ["control", "variant"];
  const openPanel = data.panels.find((panel) => panel.status === "open");
  // Tasters may be passing this device round: keep the running count out of sight.
  const hidden = Boolean(openPanel) && !peek && !data.decision;
  const tasted = data.blind.tasters > 0;
  const rows = data.results ? compareRows(data.results.control, data.results.variant, settings.gravity, settings.units).filter((row) => row.label !== "Version" || data.control.version_id !== data.variant.version_id) : [];
  const canTaste = Boolean(data.control.batch && data.variant.batch);
  const brewed = Boolean(data.control.batch?.started || data.variant.batch?.started);
  const chosen: Arm | undefined = decision === "keep_original" ? "control" : decision === "use_change" ? "variant" : undefined;
  const offerCurrent = chosen && data.control.version_id !== data.variant.version_id && data.current !== chosen;

  const startTriangle = () => run(async () => {
    if (!data.control.batch || !data.variant.batch) return;
    const panel = await apiFetch<QaPanel>(`/lab/batches/${data.control.batch.id}/qa-panels`, {
      method: "POST",
      body: JSON.stringify({ kind: "triangle", seats: data.planned_tasters, compare_batch_id: data.variant.batch.id, title: `Triangle: ${data.title}`.slice(0, 160) }),
    });
    router.push(`/qa/${panel.id}`);
  });
  const addBatch = (arm: Arm) => run(async () => show(await apiFetch<ExperimentDetail>(`/lab/experiments/${id}/batches`, { method: "POST", body: JSON.stringify({ arm }) })));
  const decide = (value: Decision | null) => run(async () => {
    show(await apiFetch<ExperimentDetail>(`/lab/experiments/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ decision: value, conclusion, make_current: Boolean(value && offerCurrent && makeCurrent) }),
    }));
  });
  const remove = () => run(async () => {
    await apiFetch(`/lab/experiments/${id}`, { method: "DELETE" });
    router.push("/experiments");
  });
  const again = data.control.version_id === data.variant.version_id
    ? `/experiments/new?version=${data.control.version_id}`
    : `/experiments/new?version=${data.control.version_id}&against=${data.variant.version_id}&design=${data.design}`;

  return (
    <div className="page-shell compact-page exp-page">
      <header className="recipe-head">
        <div className="recipe-title">
          <div className="eyebrow"><Link href="/experiments">Experiments</Link> · <Link href={`/recipes/${data.control.version_id}`}>{data.recipe_name}</Link></div>
          <h1>{data.change.text}</h1>
          <p className="muted">{data.design === "split" ? "One brew day, two fermenters" : "Two brew days"} · {STATUS_LABEL[data.status]}</p>
          {data.expectation && <p><strong>Expected:</strong> {data.expectation}</p>}
        </div>
        <div className="qa-actions"><button type="button" className="tool-button danger" onClick={() => setConfirming(!confirming)}>Delete</button></div>
      </header>
      {confirming && (
        <div className="confirm-panel" role="group" aria-label="Delete">
          <span>Delete this experiment? Batches you started stay; ones you never started are removed.</span>
          <button type="button" className="tool-button danger" disabled={busy} onClick={remove}>Delete experiment</button>
          <button type="button" className="tool-button" onClick={() => setConfirming(false)}>Cancel</button>
        </div>
      )}
      {error && <div className="alert error" role="alert">{error}</div>}

      {!data.decision && (
        <section className="card exp-nextstep" aria-label="Next step">
          <p><strong>Next:</strong> {next.text}</p>
          {next.href && <Link className="tool-button primary-tool" href={next.href}>{next.label}</Link>}
          {next.action === "triangle" && <button type="button" className="tool-button primary-tool" disabled={busy} onClick={startTriangle}>Start blind tasting</button>}
        </section>
      )}

      <div className="exp-sides">
        {sides.map((arm) => {
          const side = data[arm];
          return (
            <section key={arm} className="card" aria-label={NAMES[arm]}>
              <h2>{NAMES[arm]}</h2>
              <p className="muted small"><Link href={`/recipes/${side.version_id}`}>Recipe v{side.version_number}</Link>{side.batch ? ` · ${side.batch.started || side.batch.stage !== "brewing" ? STAGE[side.batch.stage] : "Not started"}` : ""}{side.batch?.fermenter ? ` · Fermenter ${side.batch.fermenter}` : ""}</p>
              {data.fermenter_plan && data.fermenter_plan[arm].length > 0 && <>
                <strong className="small">Into this fermenter</strong>
                <ul className="change-list">{data.fermenter_plan[arm].map((line, index) => <li key={index}>{line}</li>)}</ul>
              </>}
              {side.batch ? (
                <div className="qa-start">
                  <Link className="tool-button" href={`/batches/${side.batch.id}`}>Open batch</Link>
                  {!side.batch.packaged_on && <Link className="tool-button" href={side.batch.stage === "brewing" ? `/batches/${side.batch.id}/brew-day` : `/fermentation/${side.batch.id}`}>{side.batch.stage === "brewing" ? "Brew day" : "Fermentation"}</Link>}
                </div>
              ) : <SetUpBatch versionId={side.version_id} split={data.design === "split"} busy={busy} onNew={() => addBatch(arm)} onPick={(batchId) => run(async () => show(await apiFetch<ExperimentDetail>(`/lab/experiments/${id}/batches`, { method: "POST", body: JSON.stringify({ arm, batch_id: batchId }) })))} />}
            </section>
          );
        })}
      </div>

      {hidden ? (
        <section className="card qa-hidden">
          <p><strong>{data.blind.tasters}</strong> {data.blind.tasters === 1 ? "taster has" : "tasters have"} answered. The result stays hidden until you close the tasting.</p>
          <button type="button" className="tool-button" onClick={() => setPeek(true)}>Show result</button>
        </section>
      ) : tasted && data.verdict && (
        <section className="card" aria-labelledby="exp-verdict">
          <h2 id="exp-verdict">{data.verdict.headline} <InfoTip topic="experimentVerdict" label="the result" /></h2>
          <p>{data.verdict.text}</p>
          {data.verdict.caveats.length > 0 && <ul className="change-list">{data.verdict.caveats.map((text) => <li key={text}>{text}</li>)}</ul>}
          <div className="qa-stats exp-votes">
            <div><span>Liked A better</span><strong>{data.blind.control}</strong></div>
            <div><span>Liked B better</span><strong>{data.blind.variant}</strong></div>
            <div><span>No favorite</span><strong>{data.blind.none}</strong></div>
          </div>
        </section>
      )}

      {canTaste && (tasted || data.panels.length > 0 || data.status === "tasting") && (
        <section className="card" aria-labelledby="exp-tastings">
          <div className="section-heading">
            <h2 id="exp-tastings">Blind tastings</h2>
            {!openPanel && next.action !== "triangle" && <button type="button" className="tool-button" disabled={busy} onClick={startTriangle}>{tasted ? "Add another tasting" : "Start blind tasting"}</button>}
          </div>
          {data.panels.length > 0 ? (
            <div className="qa-list">
              {data.panels.map((panel) => (
                <Link key={panel.id} href={`/qa/${panel.id}`} className="qa-row">
                  <strong>Triangle test, {panel.held_on}</strong>
                  <span className="muted">{panel.summary.responses} tasters{panel.status === "closed" ? " · closed" : " · open"}</span>
                  {hidden ? <span className="qa-result">Open</span> : <QaResultBadge kind={panel.kind} summary={panel.summary} />}
                </Link>
              ))}
            </div>
          ) : <p className="muted">Scores from tasting sheets on each batch count too, but only a blind test shows if people can tell the beers apart.</p>}
        </section>
      )}

      {data.checks && brewed && (
        <section className="card" aria-labelledby="exp-fair">
          <h2 id="exp-fair">Was it a fair test? <InfoTip topic="experimentFair" label="a fair test" /></h2>
          <ul className="check-list">
            {data.checks.map((check) => {
              const { label, text } = checkText(check, settings.gravity, settings.temps);
              return <li key={check.key} className={`check-row exp-check ${check.status}`}><span className="check-status">{CHECK_STATUS[check.status]}</span><span><strong>{label}</strong> · {text}</span></li>;
            })}
          </ul>
        </section>
      )}

      {brewed && rows.length > 0 && (
        <section className="card" aria-labelledby="exp-numbers">
          <h2 id="exp-numbers">The two beers side by side</h2>
          <div className="compare-table" role="table" aria-label="Side by side">
            <div className="compare-row compare-head" role="row"><span /><strong>{NAMES.control}</strong><strong>{NAMES.variant}</strong></div>
            {rows.map((row) => <div key={row.label} className={row.differs ? "compare-row differs" : "compare-row"} role="row"><span>{row.label}</span><span>{row.mine}</span><span>{row.other}</span></div>)}
          </div>
        </section>
      )}

      {data.recipe_changes.length > 0 && (
        <section className="card" aria-labelledby="exp-recipe-changes">
          <h2 id="exp-recipe-changes">What differs in the recipe</h2>
          <ul className="change-list">{data.recipe_changes.map((change) => <li key={change.text}>{change.text}</li>)}</ul>
        </section>
      )}

      {data.decision ? (
        <section className="card" aria-labelledby="exp-decided">
          <h2 id="exp-decided">Decision: {DECISION_LABEL[data.decision]}</h2>
          <p className="muted">{data.decided_on}{data.current && data.decision !== "repeat" ? ` · The recipe's newest version is ${data.current === "control" ? "the original" : "the changed beer"}` : ""}</p>
          {data.conclusion && <p>{data.conclusion}</p>}
          <div className="qa-start">
            <Link className="tool-button" href={again}>Plan another round</Link>
            <button type="button" className="tool-button" disabled={busy} onClick={() => decide(null)}>Reopen</button>
          </div>
        </section>
      ) : brewed && !hidden && (
        <section className="card" aria-labelledby="exp-decide">
          <h2 id="exp-decide">Your decision <InfoTip topic="experimentDecision" label="your decision" /></h2>
          <div className="segmented" role="radiogroup" aria-label="Your decision">
            {(["keep_original", "use_change", "repeat"] as Decision[]).map((key) => (
              <button type="button" key={key} role="radio" aria-checked={decision === key} className={decision === key ? "selected" : ""} onClick={() => setDecision(key)}>{DECISION_LABEL[key]}</button>
            ))}
          </div>
          {data.verdict?.suggestion && <p className="muted small">The tasting points to: {DECISION_LABEL[data.verdict.suggestion].toLowerCase()}.</p>}
          <label className="exp-note">What did you learn?<input value={conclusion} maxLength={4000} onChange={(event) => setConclusion(event.target.value)} placeholder="Optional" /></label>
          {offerCurrent && <label className="inline-check"><input type="checkbox" checked={makeCurrent} onChange={(event) => setMakeCurrent(event.target.checked)} /> Make {chosen === "control" ? "the original" : "the changed beer"} the recipe&apos;s newest version</label>}
          <button type="button" className="tool-button primary-tool" disabled={busy || !decision} onClick={() => decision && decide(decision)}>Save decision</button>
        </section>
      )}
    </div>
  );
}

/** Shown when a side lost its batch: a new one, or one already brewed from that version. */
function SetUpBatch({ versionId, split, busy, onNew, onPick }: { versionId: string; split: boolean; busy: boolean; onNew: () => void; onPick: (batchId: string) => void }) {
  const [batches, setBatches] = useState<Batch[]>([]);
  useEffect(() => {
    if (!split) apiFetch<Batch[]>(`/lab/batches?recipe_version_id=${versionId}`).then(setBatches).catch(() => undefined);
  }, [versionId, split]);
  return (
    <div className="exp-setup">
      <p className="muted">No batch. It was cancelled.</p>
      <button type="button" className="tool-button" disabled={busy} onClick={onNew}>Set up a new batch</button>
      {batches.length > 0 && (
        <select aria-label="Use a batch I already have" value="" disabled={busy} onChange={(event) => onPick(event.target.value)}>
          <option value="" disabled>Or use a batch you already have</option>
          {batches.map((batch) => <option key={batch.id} value={batch.id}>{batch.label}</option>)}
        </select>
      )}
    </div>
  );
}
