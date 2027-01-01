"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { InfoTip } from "@/app/components/info-tip";
import { reviewLabel, styleRows, type Review, type ReviewMessage, type Suggestion } from "@/lib/aiReview";
import { ApiError, apiFetch } from "@/lib/api";
import type { GravityUnit } from "@/lib/gravity";
import { statusLabel, type Checks } from "@/lib/recipe";

type StyleName = { name: string; code: string; category: string };

function Suggestions({ items }: { items: Suggestion[] }) {
  return (
    <ol className="suggestions">
      {items.map((s, index) => (
        <li key={index}>
          <strong>{s.change}</strong> <span className={`confidence ${s.confidence}`}>{s.confidence} confidence</span>
          <div className="muted">{s.area} · {s.why}</div>
        </li>
      ))}
    </ol>
  );
}

function Points({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return <><h3>{title}</h3><ul>{items.map((item) => <li key={item}>{item}</li>)}</ul></>;
}

/** The recipe's numbers against the BJCP style it is judged as, and its own style when that is
 * another one. From the app's own checks: instant and free. */
function StylePreview({ own, asked, unit }: { own: Checks; asked: Checks; unit: GravityUnit }) {
  const rows = styleRows(own, asked, unit);
  const other = own !== asked;
  if (!asked.style) return <p className="muted small">This recipe has no BJCP style to compare with. Pick one above, or set it in Edit.</p>;
  if (!rows.length) return <p className="muted small">This recipe has no calculated numbers to compare yet.</p>;
  return (
    <div className="style-preview">
      <table>
        <caption>Your numbers as {asked.style.name} <small>{asked.style.guide} {asked.style.code}</small></caption>
        <thead><tr><th scope="col"></th><th scope="col">Recipe</th>{other && <th scope="col">{own.style?.name ?? "Own style"}</th>}<th scope="col">{asked.style.name}</th><th scope="col"><span className="sr-only">Result</span></th></tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}><th scope="row">{row.label}</th><td><strong>{row.value}</strong></td>{other && <td>{row.own}</td>}<td>{row.asked}</td><td className={`check-row-status ${row.status}`}>{statusLabel(row.status)}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Questions({ review, onAnswer }: { review: Review; onAnswer: (message: ReviewMessage) => void }) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function ask(event: FormEvent) {
    event.preventDefault();
    if (!question.trim()) return;
    setError("");
    setBusy(true);
    try {
      onAnswer(await apiFetch<ReviewMessage>(`/ai-reviews/${review.id}/messages`, { method: "POST", body: JSON.stringify({ question: question.trim() }) }));
      setQuestion("");
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "The question could not be answered.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="review-chat" aria-label="Questions about this review">
      <h3>Ask about this review</h3>
      <div aria-live="polite">
        {review.messages.map((message) => (
          <div className="review-exchange" key={message.id}>
            <p className="review-question"><span className="sr-only">You asked: </span>{message.question}</p>
            <p className="review-answer">{message.answer.answer}</p>
            {message.answer.suggestions.length > 0 && <Suggestions items={message.answer.suggestions} />}
          </div>
        ))}
      </div>
      <form onSubmit={ask}>
        <textarea aria-label="Your question" rows={2} maxLength={1000} disabled={busy} placeholder={review.messages.length ? "Ask another question" : "What if I moved half the boil hops to the whirlpool?"} value={question} onChange={(event) => setQuestion(event.target.value)} />
        <button className="primary" disabled={busy || !question.trim()}>{busy ? "Thinking… (can take a minute)" : "Ask"}</button>
      </form>
      {error && <p className="field-error" role="alert">{error}</p>}
    </section>
  );
}

/** Advice from the AI on this version, as its own style or as another one, with follow-up
 * questions. It never edits the recipe; you choose what to change. */
export function AiReview({ versionId, ownStyle, ownChecks, gravityUnit }: { versionId: string; ownStyle: string | null; ownChecks: Checks; gravityUnit: GravityUnit }) {
  const [reviews, setReviews] = useState<Review[]>([]);
  const [shownId, setShownId] = useState("");
  const [styles, setStyles] = useState<StyleName[]>([]);
  const [style, setStyle] = useState(""); // "" = the recipe's own style
  const [styleChecks, setStyleChecks] = useState<Checks>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<Review[]>(`/recipe-versions/${versionId}/ai-reviews`)
      .then((loaded) => {
        setReviews(loaded);
        setStyle((picked) => picked || (loaded[0]?.what_if_style ?? ""));
      })
      .catch((cause: Error) => setError(cause.message));
    apiFetch<StyleName[]>("/styles").then(setStyles).catch(() => undefined);
  }, [versionId]);

  useEffect(() => {
    if (!style) return;
    let current = true;
    apiFetch<Checks>(`/recipe-versions/${versionId}/checks?style=${encodeURIComponent(style)}`)
      .then((checks) => { if (current) setStyleChecks(checks); })
      .catch((cause: Error) => { if (current) setError(cause.message); });
    return () => { current = false; };
  }, [versionId, style]);

  async function ask() {
    setError("");
    setBusy(true);
    try {
      const created = await apiFetch<Review>(`/recipe-versions/${versionId}/ai-reviews`, { method: "POST", body: JSON.stringify({ what_if_style: style || null }) });
      setReviews((current) => [created, ...current]);
      setShownId(created.id);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "The review could not be created.");
    } finally {
      setBusy(false);
    }
  }

  // The numbers on top follow the review that is showing.
  function show(id: string) {
    const picked = reviews.find((item) => item.id === id)?.what_if_style ?? "";
    setShownId(id);
    if (picked !== style) setStyleChecks(undefined);
    setStyle(picked);
  }

  function addMessage(reviewId: string, message: ReviewMessage) {
    setReviews((current) => current.map((item) => (item.id === reviewId ? { ...item, messages: [...item.messages, message] } : item)));
  }

  const review = reviews.find((item) => item.id === shownId) ?? reviews[0];
  const reviewed = reviews.some((item) => (item.what_if_style ?? "") === style);
  const action = style ? `Review as ${style}` : reviewed ? "Review again" : "Ask for a review";
  const others = styles.filter((item) => item.name.toLowerCase() !== ownStyle?.toLowerCase());
  const categories = [...new Set(others.map((item) => item.category))];
  return (
    <section className="card" aria-labelledby="ai-review-heading">
      <div className="section-heading">
        <div><div className="eyebrow">Advice only · never edits the recipe</div><h2 id="ai-review-heading">AI review <InfoTip topic="aiReview" label="AI review" /></h2></div>
      </div>
      <div className="review-ask">
        <label>Judge it as
          <select value={style} disabled={busy} onChange={(event) => { setStyle(event.target.value); setStyleChecks(undefined); setError(""); }}>
            <option value="">{ownStyle ? `${ownStyle} (this recipe)` : "This recipe, no style set"}</option>
            {categories.map((category) => (
              <optgroup key={category} label={category}>
                {others.filter((item) => item.category === category).map((item) => <option key={item.code + item.name} value={item.name}>{item.name}</option>)}
              </optgroup>
            ))}
          </select>
        </label>
        <button className="primary" onClick={ask} disabled={busy}>{busy ? "Reviewing… (can take a few minutes)" : action}</button>
      </div>
      {!style && <StylePreview own={ownChecks} asked={ownChecks} unit={gravityUnit} />}
      {style && styleChecks && <StylePreview own={ownChecks} asked={styleChecks} unit={gravityUnit} />}
      {error && <p className="field-error" role="alert">{error}</p>}
      {!review && !error && <p className="muted">The review reads the numbers, checks, taste target and every tasting of this version, and suggests up to five changes for the next one. Pick another style above to see how the feedback would change.</p>}
      {review && (
        <div className="ai-review">
          {reviews.length > 1 && (
            <label className="review-pick">Showing
              <select value={review.id} onChange={(event) => show(event.target.value)}>
                {reviews.map((item) => <option key={item.id} value={item.id}>{reviewLabel(item, ownStyle)}</option>)}
              </select>
            </label>
          )}
          {review.what_if_style && <h3>What if this were {review.what_if_style}?</h3>}
          <p>{review.review.summary}</p>
          <Points title={ownStyle ? `What changes from ${ownStyle}` : "What changes"} items={review.review.style_change} />
          {review.review.suggestions.length > 0 && <><h3>{review.what_if_style ? `To make it ${review.what_if_style}` : "Try next time"}</h3><Suggestions items={review.review.suggestions} /></>}
          <Points title="Working well" items={review.review.strengths} />
          <Points title="Watch for on the next batch" items={review.review.watch_for} />
          {review.what_if_style && <p className="review-edit"><Link className="tool-button" href={`/recipes/${versionId}/edit?style=${encodeURIComponent(review.what_if_style)}`}>Edit the recipe as {review.what_if_style}</Link></p>}
          <p className="muted small">{new Date(review.created_at).toLocaleString()} · {review.model}</p>
          <Questions key={review.id} review={review} onAnswer={(message) => addMessage(review.id, message)} />
        </div>
      )}
    </section>
  );
}
