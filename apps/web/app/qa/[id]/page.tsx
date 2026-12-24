"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { QaResultBadge } from "@/app/components/qa-result";
import { ApiError, apiFetch } from "@/lib/api";
import { offFlavorLabel } from "@/lib/lab";
import { KIND_LABEL, nextOpenSeat, offFlavorRows, pourRows, preferenceText, type QaPanel, type QaPreference } from "@/lib/qa";

/** One QA panel: result, pass-around taster form, pour sheet and every answer. */
export default function QaPanelPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [panel, setPanel] = useState<QaPanel>();
  const [offFlavors, setOffFlavors] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [formError, setFormError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const [taster, setTaster] = useState("");
  const [ttb, setTtb] = useState<boolean>();
  const [seat, setSeat] = useState<number>();
  const [picked, setPicked] = useState("");
  const [liked, setLiked] = useState<QaPreference>();
  const [ticked, setTicked] = useState<string[]>([]);
  const [comment, setComment] = useState("");
  const [peek, setPeek] = useState(false);

  useEffect(() => {
    Promise.all([apiFetch<QaPanel>(`/lab/qa-panels/${id}`), apiFetch<{ off_flavors: string[] }>("/lab/vocabulary")])
      .then(([loaded, vocabulary]) => { setPanel(loaded); setOffFlavors(vocabulary.off_flavors); })
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError(reason instanceof ApiError && reason.status === 404 ? "This panel no longer exists." : "Could not load the panel.");
      });
  }, [id, router]);

  if (error) return <div className="page-shell compact-page"><div className="alert error" role="alert">{error}</div><Link href="/qa">All panels</Link></div>;
  if (!panel) return <div className="page-shell compact-page"><p className="muted">Loading panel…</p></div>;

  const seats = panel.setup.seats ?? [];
  const openSeat = nextOpenSeat(seats);
  const currentSeat = seats.find((item) => item.seat === (seat ?? openSeat?.seat));
  const summary = panel.summary;
  const target = panel.brand?.target;

  async function answer(event: FormEvent) {
    event.preventDefault();
    if (!panel) return;
    setBusy(true);
    setFormError("");
    try {
      const updated = await apiFetch<QaPanel>(`/lab/qa-panels/${panel.id}/responses`, {
        method: "POST",
        body: JSON.stringify({
          taster,
          true_to_brand: panel.kind === "true_to_brand" ? ttb ?? null : null,
          seat: panel.kind === "triangle" ? currentSeat?.seat ?? null : null,
          picked_code: panel.kind === "triangle" ? picked : null,
          preference: panel.kind === "triangle" ? liked ?? null : null,
          off_flavors: ticked,
          comment: comment || null,
        }),
      });
      setPanel(updated);
      setSaved(`Saved ${taster}'s answer. Pass it to the next taster.`);
      setTaster(""); setTtb(undefined); setSeat(undefined); setPicked(""); setLiked(undefined); setTicked([]); setComment("");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (cause) {
      setFormError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function setStatus(status: "open" | "closed") {
    if (!panel) return;
    setPanel(await apiFetch<QaPanel>(`/lab/qa-panels/${panel.id}`, { method: "PATCH", body: JSON.stringify({ status }) }));
  }

  async function remove() {
    if (!panel || !window.confirm(`Delete "${panel.title}" and its ${summary.responses} answers?`)) return;
    await apiFetch(`/lab/qa-panels/${panel.id}`, { method: "DELETE" });
    router.push("/qa");
  }

  // While tasters pass the device round, hide the running result so nobody is swayed by it.
  const showResults = panel.status === "closed" || peek;
  // The names of the beers often give away what was changed.
  const hideNames = panel.kind === "triangle" && !showResults;
  const ready = taster.trim() && (panel.kind === "true_to_brand" ? ttb !== undefined : Boolean(picked && currentSeat));
  return (
    <div className="page-shell compact-page qa-page">
      <header className="recipe-head">
        <div className="recipe-title">
          <div className="eyebrow"><Link href="/qa">QA panels</Link> · <Link href={`/batches/${panel.batch_id}`}>{hideNames ? "Batch" : panel.batch_label}</Link></div>
          <h1>{hideNames ? "Triangle test" : panel.title}</h1>
          <p className="muted">{KIND_LABEL[panel.kind]} · {panel.held_on}{panel.status === "closed" ? " · closed" : ""}</p>
        </div>
        <div className="qa-actions">
          {panel.status === "open"
            ? <button type="button" className="tool-button" onClick={() => setStatus("closed")}>Close panel</button>
            : <button type="button" className="tool-button" onClick={() => setStatus("open")}>Reopen</button>}
          <button type="button" className="tool-button danger" onClick={remove}>Delete</button>
        </div>
      </header>

      {!showResults && (
        <section className="card qa-hidden">
          <p><strong>{summary.responses}</strong> {summary.responses === 1 ? "taster has" : "tasters have"} answered. Results stay hidden while the panel is open so tasters aren&apos;t swayed.</p>
          <button type="button" className="tool-button" onClick={() => setPeek(true)}>Show results</button>
        </section>
      )}

      {showResults && <section className={`card qa-summary ${summary.result}`} aria-labelledby="qa-result-heading">
        <h2 id="qa-result-heading">Result <QaResultBadge kind={panel.kind} summary={summary} /> <InfoTip topic="qaResult" label="result" /></h2>
        <p>{summary.message}</p>
        {panel.kind === "triangle" && preferenceText(summary, panel.setup.sample_a ?? "A", panel.setup.sample_b ?? "B") && <p>{preferenceText(summary, panel.setup.sample_a ?? "A", panel.setup.sample_b ?? "B")}</p>}
        <div className="qa-stats">
          <div><span>Tasters</span><strong>{summary.responses}</strong></div>
          {panel.kind === "true_to_brand" ? (
            <>
              <div><span>True to brand</span><strong>{summary.percent ?? "–"}{summary.percent !== null && summary.percent !== undefined ? "%" : ""}</strong></div>
              <div><span>Pass at</span><strong>{panel.pass_percent}%</strong></div>
            </>
          ) : (
            <>
              <div><span>Picked odd cup</span><strong>{summary.correct ?? 0}</strong></div>
              <div><span>Needed</span><strong>{summary.needed ?? "–"}</strong></div>
            </>
          )}
        </div>
        {offFlavorRows(summary).length > 0 && (
          <div className="qa-offs">
            {offFlavorRows(summary).map((row) => (
              <span key={row.key} className={row.flagged ? "chip selected" : "chip"}>{offFlavorLabel(row.key)} {row.count} ({row.percent}%)</span>
            ))}
          </div>
        )}
        {panel.status === "open" && <button type="button" className="tool-button qa-hide" onClick={() => setPeek(false)}>Hide results</button>}
      </section>}

      {panel.status === "open" && (
        <section className="card" aria-labelledby="qa-taster-heading">
          <h2 id="qa-taster-heading">Next taster <InfoTip topic="qaTaster" label="taster form" /></h2>
          {saved && <p className="ok-text" aria-live="polite">{saved}</p>}
          {panel.kind === "true_to_brand" && panel.brand && (
            <div className="qa-brand">
              <strong>{panel.brand.recipe}{panel.brand.style ? ` · ${panel.brand.style}` : ""}</strong>
              {target ? (
                <dl>
                  {target.summary && <div><dt>Should be</dt><dd>{target.summary}</dd></div>}
                  {target.aroma && <div><dt>Aroma</dt><dd>{target.aroma}</dd></div>}
                  {target.appearance && <div><dt>Appearance</dt><dd>{target.appearance}</dd></div>}
                  {target.flavor && <div><dt>Flavor</dt><dd>{target.flavor}</dd></div>}
                  {target.mouthfeel && <div><dt>Mouthfeel</dt><dd>{target.mouthfeel}</dd></div>}
                  {target.descriptors.length > 0 && <div><dt>Words</dt><dd>{target.descriptors.join(", ")}</dd></div>}
                </dl>
              ) : <p className="muted small">No taste target yet. Add one on the recipe&apos;s Target tab so tasters know what the brand should taste like.</p>}
            </div>
          )}
          <form className="qa-taster" onSubmit={answer}>
            <label>Taster name<input value={taster} onChange={(event) => setTaster(event.target.value)} maxLength={120} required placeholder="Name or initials" /></label>
            {panel.kind === "true_to_brand" ? (
              <fieldset className="qa-choice">
                <legend>Is it true to brand?</legend>
                <button type="button" aria-pressed={ttb === true} className={ttb === true ? "chip yes selected-ok" : "chip"} onClick={() => setTtb(true)}>Yes, true to brand</button>
                <button type="button" aria-pressed={ttb === false} className={ttb === false ? "chip selected" : "chip"} onClick={() => setTtb(false)}>No, not true to brand</button>
              </fieldset>
            ) : seats.length > 0 && (
              <>
                <label>Seat
                  <select value={currentSeat?.seat ?? ""} onChange={(event) => { setSeat(Number(event.target.value)); setPicked(""); setLiked(undefined); }}>
                    {seats.map((item) => <option key={item.seat} value={item.seat} disabled={item.answered}>Seat {item.seat}{item.answered ? " (done)" : ""}</option>)}
                  </select>
                </label>
                {currentSeat ? (
                  <fieldset className="qa-choice">
                    <legend>Which cup is different from the other two?</legend>
                    {currentSeat.cups.map((cup) => (
                      <button type="button" key={cup.code} aria-pressed={picked === cup.code} className={picked === cup.code ? "chip cup selected-ok" : "chip cup"} onClick={() => setPicked(cup.code)}>{cup.code}</button>
                    ))}
                  </fieldset>
                ) : <p className="muted">Every seat has answered.</p>}
                {picked && (
                  <fieldset className="qa-choice">
                    <legend>Which do you like better?</legend>
                    {([["odd", `Cup ${picked}`], ["pair", "The other two"], ["none", "No favorite"]] as [QaPreference, string][]).map(([key, label]) => (
                      <button type="button" key={key} aria-pressed={liked === key} className={liked === key ? "chip selected-ok" : "chip"} onClick={() => setLiked(liked === key ? undefined : key)}>{label}</button>
                    ))}
                  </fieldset>
                )}
              </>
            )}
            <fieldset className="off-flavors">
              <legend>Off-flavors you notice</legend>
              {offFlavors.map((key) => (
                <button type="button" key={key} aria-pressed={ticked.includes(key)} className={ticked.includes(key) ? "chip selected" : "chip"} onClick={() => setTicked(ticked.includes(key) ? ticked.filter((item) => item !== key) : [...ticked, key])}>{offFlavorLabel(key)}</button>
              ))}
            </fieldset>
            <label>Comment<input value={comment} onChange={(event) => setComment(event.target.value)} maxLength={2000} placeholder="Optional" /></label>
            {formError && <p className="field-error" role="alert">{formError}</p>}
            <button className="primary" disabled={busy || !ready}>Save answer</button>
          </form>
        </section>
      )}

      {panel.kind === "triangle" && seats.length > 0 && (
        <details className="card qa-pour">
          <summary><strong>Pour sheet</strong> (for the pourer, not the tasters) <InfoTip topic="pourSheet" label="pour sheet" /></summary>
          <p className="muted small">A = {panel.setup.sample_a} · B = {panel.setup.sample_b}. Write each code on a cup and pour the beer shown.</p>
          <div className="qa-pour-table">
            {pourRows(seats, panel.setup.sample_a ?? "A", panel.setup.sample_b ?? "B").map((row) => (
              <div key={row.seat} className={row.answered ? "done" : ""}><strong>Seat {row.seat}</strong><span>{row.cups}</span></div>
            ))}
          </div>
        </details>
      )}

      {showResults && panel.responses.length > 0 && (
        <section className="card" aria-labelledby="qa-answers-heading">
          <h2 id="qa-answers-heading">Answers</h2>
          <div className="qa-answers">
            {panel.responses.map((response) => (
              <div key={response.id}>
                <strong>{response.taster}</strong>
                <span>
                  {panel.kind === "true_to_brand"
                    ? (response.true_to_brand ? "True to brand" : "Not true to brand")
                    : `Seat ${response.seat}: picked ${response.picked_code} (${response.correct ? "right" : "wrong"})`}
                </span>
                <span className="off-flavor-line">{response.off_flavors.map(offFlavorLabel).join(", ")}</span>
                <span className="muted">{response.comment}</span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
