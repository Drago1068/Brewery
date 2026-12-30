"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";

import { apiFetch } from "@/lib/api";
import { lessonHref, openTestKey, type AcademyTest, type TestKind, type TestResult } from "@/lib/academy";
import { DONT_KNOW, toSubmission } from "@/lib/placement";

type Saved = { test: AcademyTest; choices: Record<string, number> };

const HEADLINE: Record<TestKind, [string, string]> = {
  lesson: ["Lesson learned", "Not yet"],
  module: ["Module passed", "Not passed yet"],
  exam: ["Course exam passed", "Not passed yet"],
  review: ["Review done", "Review done"],
};

/** A lesson check, module test, course exam or review: the questions, then the answers explained.
 * Half-finished answers survive a reload, because an exam on a phone gets interrupted. */
export function TestRunner({ kind, subject, onFinished, after }: {
  kind: TestKind;
  subject: string;
  onFinished?: (result: TestResult) => void;
  after?: React.ReactNode;
}) {
  const key = openTestKey(kind, subject);
  const [test, setTest] = useState<AcademyTest>();
  const [choices, setChoices] = useState<Record<string, number>>({});
  const [result, setResult] = useState<TestResult>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [round, setRound] = useState(0);
  const top = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let current = true;
    const saved = window.sessionStorage.getItem(key);
    const opened: Promise<Saved> = saved
      ? Promise.resolve(JSON.parse(saved) as Saved)
      : apiFetch<AcademyTest>(`/academy/tests/${kind}/${encodeURIComponent(subject)}`).then((fresh) => ({ test: fresh, choices: {} }));
    opened
      .then((loaded) => { if (current) { setTest(loaded.test); setChoices(loaded.choices); } })
      .catch((reason: Error) => { if (current) setError(reason.message); });
    return () => { current = false; };
  }, [key, kind, subject, round]);

  function choose(question: string, option: number) {
    const next = { ...choices, [question]: option };
    setChoices(next);
    if (test) window.sessionStorage.setItem(key, JSON.stringify({ test, choices: next } satisfies Saved));
  }

  function again() {
    window.sessionStorage.removeItem(key);
    setTest(undefined); setResult(undefined); setChoices({}); setError("");
    setRound(round + 1);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!test) return;
    const left = test.questions.filter((question) => choices[question.id] === undefined);
    if (left.length > 0) {
      setError(`${left.length} question${left.length === 1 ? "" : "s"} still open. Choose "I don't know" rather than guessing.`);
      document.getElementById(`q-${left[0].id}`)?.scrollIntoView({ block: "center" });
      return;
    }
    setBusy(true); setError("");
    try {
      const scored = await apiFetch<TestResult>(`/academy/tests/${kind}/${encodeURIComponent(subject)}`, {
        method: "POST",
        body: JSON.stringify({ answers: toSubmission(choices) }),
      });
      window.sessionStorage.removeItem(key);
      setResult(scored);
      onFinished?.(scored);
      top.current?.scrollIntoView({ block: "start" });
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const answered = test ? test.questions.filter((question) => choices[question.id] !== undefined).length : 0;
  return (
    <div ref={top} className="academy-test">
      {result ? (
        <TestReport result={result} again={again} after={after} />
      ) : test?.questions.length === 0 ? (
        <p>Nothing to review right now. Questions come back here a day to a few months after you answer them.</p>
      ) : test ? (
        <form className="quiz" onSubmit={submit}>
          {test.questions.map((question, index) => (
            <div key={question.id} id={`q-${question.id}`} className="quiz-question" role="radiogroup" aria-label={question.prompt}>
              <p>{index + 1}. {question.prompt}</p>
              {[...question.options, { key: DONT_KNOW, text: "I don't know" }].map((option) => (
                <label key={option.key} className={option.key === DONT_KNOW ? "muted" : undefined}>
                  <input type="radio" name={question.id} checked={choices[question.id] === option.key} onChange={() => choose(question.id, option.key)} /> {option.text}
                </label>
              ))}
            </div>
          ))}
          {error && <p role="alert" className="field-error">{error}</p>}
          <div className="quiz-submit">
            <button className="primary" disabled={busy}>{busy ? "Checking…" : "Check my answers"}</button>
            <span className="muted">{answered} of {test.questions.length} answered</span>
          </div>
        </form>
      ) : error ? (
        <div role="alert" className="alert error">{error}</div>
      ) : (
        <p className="muted">Loading questions…</p>
      )}
      {error && test && !result && <button type="button" className="tool-button" onClick={again}>Start again</button>}
    </div>
  );
}

function TestReport({ result, again, after }: { result: TestResult; again: () => void; after?: React.ReactNode }) {
  const missed = result.results.filter((item) => !item.correct);
  const right = result.results.filter((item) => item.correct);
  const weakest = [...result.by_module].sort((a, b) => a.correct / a.out_of - b.correct / b.out_of);
  return (
    <div className="test-report" aria-live="polite">
      <h2 className={result.passed ? "report-pass" : "report-fail"}>
        {HEADLINE[result.kind][result.passed ? 0 : 1]}: {result.correct} of {result.out_of} right
      </h2>
      <p className="muted">
        {result.kind === "review"
          ? "Right answers come back later each time. Missed ones come back tomorrow."
          : `You need ${result.pass_percent}% to pass. The questions come back in Review, so you keep what you learned.`}
      </p>
      <div className="button-row">
        {result.passed && after}
        {result.kind !== "review" && <button type="button" className="tool-button" onClick={again}>{result.passed ? "Take it again" : "Try again"}</button>}
        <Link className="tool-button" href="/learn">Academy</Link>
      </div>
      {result.kind === "exam" && (
        <ul className="module-scores" aria-label="Results by module">
          {weakest.map((module) => (
            <li key={module.id}><span>{module.title}</span><strong className={module.correct === module.out_of ? "" : "warn-text"}>{module.correct}/{module.out_of}</strong></li>
          ))}
        </ul>
      )}
      {missed.length > 0 && <>
        <h3>To look at again</h3>
        <ul className="answer-list">{missed.map((item) => (
          <li key={item.id}>
            <strong>{item.prompt}</strong>
            <span>{item.your_answer ? <>You chose: {item.your_answer}</> : "You chose: I don't know"}</span>
            <span className="right-answer">Right answer: {item.right_answer}</span>
            <span>{item.explanation}</span>
            {result.kind !== "lesson" && <Link href={lessonHref(item.lesson_id)}>Read: {item.lesson_title}</Link>}
          </li>
        ))}</ul>
      </>}
      {right.length > 0 && (
        <details>
          <summary>{right.length} right answer{right.length === 1 ? "" : "s"}, with the reasons</summary>
          <ul className="answer-list">{right.map((item) => (
            <li key={item.id}><strong>{item.prompt}</strong><span className="right-answer">{item.right_answer}</span><span>{item.explanation}</span></li>
          ))}</ul>
        </details>
      )}
    </div>
  );
}
