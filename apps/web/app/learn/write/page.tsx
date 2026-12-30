"use client";

import Link from "next/link";
import { FormEvent, Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { apiFetch } from "@/lib/api";
import { lessonHref, type Overview, type OwnLesson, type OwnQuestion } from "@/lib/academy";

import { LessonText } from "../lesson-text";
import { useAcademy } from "../use-academy";

const emptyQuestion = (): OwnQuestion => ({ number: null, prompt: "", options: ["", "", "", ""], answer: 0, explanation: "" });

export default function WriteLesson() {
  return <Suspense><Loader /></Suspense>;
}

function Loader() {
  const id = useSearchParams().get("lesson");
  return id ? <Existing id={id} /> : <Editor />;
}

function Existing({ id }: { id: string }) {
  const { data, error } = useAcademy<OwnLesson>(`/academy/own-lessons/${id}`);
  if (data) return <Editor saved={data} />;
  return <div className="page-shell compact-page learn-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading lesson…</p>}</div>;
}

function Editor({ saved }: { saved?: OwnLesson }) {
  const router = useRouter();
  const { data: course } = useAcademy<Overview>("/academy");
  const [moduleId, setModuleId] = useState(saved?.module_id ?? "new");
  const [title, setTitle] = useState(saved?.title ?? "");
  const [body, setBody] = useState(saved?.body ?? "");
  const [sourceTitle, setSourceTitle] = useState(saved?.source_title ?? "");
  const [sourceUrl, setSourceUrl] = useState(saved?.source_url ?? "");
  const [questions, setQuestions] = useState<OwnQuestion[]>(
    () => saved?.questions.map((q) => ({ ...q, options: [...q.options, "", "", "", ""].slice(0, Math.max(4, q.options.length)) })) ?? [emptyQuestion()],
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const change = (index: number, part: Partial<OwnQuestion>) =>
    setQuestions((current) => current.map((q, i) => (i === index ? { ...q, ...part } : q)));

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    const cleaned: OwnQuestion[] = [];
    for (const [index, question] of questions.entries()) {
      const right = question.options[question.answer]?.trim();
      const options = question.options.map((option) => option.trim()).filter(Boolean);
      if (!right || options.length < 2) { setError(`Question ${index + 1} needs at least two answers, with the right one filled in and marked.`); return; }
      if (new Set(options).size !== options.length) { setError(`Question ${index + 1} has the same answer twice.`); return; }
      cleaned.push({ ...question, options, answer: options.indexOf(right) });
    }
    setBusy(true);
    try {
      const lesson = await apiFetch<OwnLesson>(saved ? `/academy/own-lessons/${saved.id}` : "/academy/own-lessons", {
        method: saved ? "PUT" : "POST",
        body: JSON.stringify({ module_id: moduleId, title, body, source_title: sourceTitle.trim() || null, source_url: sourceUrl.trim() || null, questions: cleaned }),
      });
      router.push(lessonHref(lesson.id));
    } catch (reason) {
      setError((reason as Error).message);
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await apiFetch(`/academy/own-lessons/${saved!.id}`, { method: "DELETE" });
      router.push("/learn");
    } catch (reason) {
      setError((reason as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="page-shell compact-page learn-page">
      <p className="small"><Link href="/learn">Academy</Link></p>
      <h1>{saved ? "Edit lesson" : "Add a lesson"} <InfoTip topic="ownLesson" label="your own lessons" /></h1>
      <p className="muted">A new hop, a new piece of equipment, how you do things here. Everyone in this brewery can read it, and its questions join the module test and reviews.</p>
      <form className="lesson-form" onSubmit={save}>
        <section className="card compact-card">
          <label>Title<input required maxLength={120} value={title} onChange={(event) => setTitle(event.target.value)} placeholder="e.g. Using Krush in the whirlpool" /></label>
          <label>Module
            <select value={moduleId} onChange={(event) => setModuleId(event.target.value)}>
              {course ? course.modules.map((module) => <option key={module.id} value={module.id}>{module.title}</option>) : <option value={moduleId}>Loading…</option>}
            </select>
          </label>
          <label>Lesson<textarea required rows={10} maxLength={20000} value={body} onChange={(event) => setBody(event.target.value)} /></label>
          <p className="small muted">Leave an empty line between paragraphs. Start a line with - for a list or ### for a heading. Put **two stars** around words to make them bold.</p>
          {body.trim() && <details><summary>Preview</summary><LessonText body={body} /></details>}
          <div className="form-row">
            <label>Source (optional)<input maxLength={200} value={sourceTitle} onChange={(event) => setSourceTitle(event.target.value)} placeholder="e.g. Supplier's data sheet" /></label>
            <label>Link (optional)<input type="url" maxLength={500} value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value)} placeholder="https://" /></label>
          </div>
        </section>
        {questions.map((question, index) => (
          <fieldset key={index} className="card compact-card" aria-label={`Question ${index + 1}`}>
            <div className="list-head">
              <h2 className="compact-title">Question {index + 1}</h2>
              {questions.length > 1 && <button type="button" className="tool-button" onClick={() => setQuestions((current) => current.filter((_, i) => i !== index))}>Remove</button>}
            </div>
            <label>Question<input required maxLength={500} value={question.prompt} onChange={(event) => change(index, { prompt: event.target.value })} /></label>
            <p className="small muted">Mark the right answer. Two answers are enough; four is harder to guess.</p>
            {question.options.map((option, i) => (
              <div key={i} className="option-row">
                <input type="radio" name={`right-${index}`} aria-label={`Answer ${i + 1} is right`} checked={question.answer === i} onChange={() => change(index, { answer: i })} />
                <input aria-label={`Answer ${i + 1}`} maxLength={300} value={option} onChange={(event) => change(index, { options: question.options.map((o, j) => (j === i ? event.target.value : o)) })} />
              </div>
            ))}
            <label>Why it is right<input required maxLength={1000} value={question.explanation} onChange={(event) => change(index, { explanation: event.target.value })} /></label>
          </fieldset>
        ))}
        {questions.length < 20 && <button type="button" className="tool-button" onClick={() => setQuestions((current) => [...current, emptyQuestion()])}>+ Add a question</button>}
        {error && <p className="field-error" role="alert">{error}</p>}
        <div className="button-row">
          <button className="primary" disabled={busy}>{busy ? "Saving…" : "Save lesson"}</button>
          <Link className="tool-button" href={saved ? lessonHref(saved.id) : "/learn"}>Cancel</Link>
          {saved && !deleting && <button type="button" className="tool-button danger" onClick={() => setDeleting(true)}>Delete lesson</button>}
        </div>
        {deleting && (
          <div className="alert" role="alertdialog" aria-label="Delete lesson">
            <p>Delete this lesson and its questions? This can&apos;t be undone.</p>
            <div className="button-row">
              <button type="button" className="tool-button danger-solid" disabled={busy} onClick={remove}>Delete it</button>
              <button type="button" className="tool-button" onClick={() => setDeleting(false)}>Keep it</button>
            </div>
          </div>
        )}
      </form>
    </div>
  );
}
