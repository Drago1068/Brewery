"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { DONT_KNOW, Placement, Quiz, byTopic, toSubmission, unanswered } from "@/lib/placement";

export default function PlacementQuiz() {
  const router = useRouter();
  const [quiz, setQuiz] = useState<Quiz>();
  const [placement, setPlacement] = useState<Placement>();
  const [choices, setChoices] = useState<Record<string, number>>({});
  const [retaking, setRetaking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<Quiz>("/education/placement/quiz")
      .then(setQuiz)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load the placement quiz.");
      });
    apiFetch<Placement>("/education/placement/latest").then(setPlacement).catch(() => undefined);
  }, [router]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!quiz) return;
    const left = unanswered(quiz, choices);
    if (left > 0) { setError(`${left} questions still need an answer (or "I don't know").`); return; }
    setBusy(true); setError("");
    try {
      const result = await apiFetch<Placement>("/education/placement", {
        method: "POST",
        body: JSON.stringify({ answers: toSubmission(choices) }),
      });
      setPlacement(result); setRetaking(false); setChoices({});
      window.scrollTo({ top: 0 });
    } catch {
      setError("Could not save your answers. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const showQuiz = quiz && (!placement || retaking);
  return <div className="page-shell">
    <section className="card">
      <div className="eyebrow"><Link href="/learn">Academy</Link></div>
      <h1>Placement quiz</h1>
      <p>24 questions across eight brewing topics, three levels each. Choose &quot;I don&apos;t know&quot; rather than guessing; the result decides where your study plan starts.</p>
      {error && <p role="alert" className="alert error">{error}</p>}
    </section>

    {placement && !retaking && <section className="card" aria-live="polite">
      <div className="section-heading"><div><div className="eyebrow">Your placement · {new Date(placement.created_at).toLocaleDateString()}</div><h2>Overall: {placement.overall_level}</h2></div><button type="button" className="secondary dark" onClick={() => setRetaking(true)}>Retake</button></div>
      <p>Study plan, weakest topic first. <Link href="/learn">The Academy</Link> now suggests lessons in this order.</p>
      <ol className="study-plan">{placement.topic_results.map((topic) => <li key={topic.topic}>
        <strong>{topic.title}</strong> · {topic.placement} ({topic.correct}/{topic.out_of}) · {topic.next_step}
        {topic.review.length > 0 && <ul>{topic.review.map((item) => <li key={item.id}>
          <em>{item.prompt}</em><br />Answer: {item.correct_answer}{item.your_answer ? ` (you chose: ${item.your_answer})` : " (you chose: I don't know)"}<br />{item.explanation}
        </li>)}</ul>}
      </li>)}</ol>
    </section>}

    {showQuiz && <form className="card quiz" onSubmit={submit}>
      {byTopic(quiz).map(([title, questions]) => <fieldset key={title}>
        <legend>{title}</legend>
        {questions.map((question) => <div key={question.id} className="quiz-question" role="radiogroup" aria-label={question.prompt}>
          <p>{question.prompt}</p>
          {[...question.options.map((option, index) => [option, index] as const), ["I don't know", DONT_KNOW] as const].map(([label, index]) =>
            <label key={index}><input type="radio" name={question.id} checked={choices[question.id] === index} onChange={() => setChoices({ ...choices, [question.id]: index })} /> {label}</label>)}
        </div>)}
      </fieldset>)}
      <button className="primary" disabled={busy}>See my placement</button>
    </form>}
  </div>;
}
