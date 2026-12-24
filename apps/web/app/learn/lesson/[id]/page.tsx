"use client";

import Link from "next/link";
import { useState } from "react";
import { useParams } from "next/navigation";

import { LEVELS, lessonHref, type LessonDetail } from "@/lib/academy";

import { LessonText } from "../../lesson-text";
import { TestRunner } from "../../test-runner";
import { useAcademy } from "../../use-academy";

export default function LessonPage() {
  const { id } = useParams<{ id: string }>();
  const { data: lesson, error, reload } = useAcademy<LessonDetail>(`/academy/lessons/${id}`);
  const [checking, setChecking] = useState(false);

  if (!lesson) {
    return <div className="page-shell compact-page learn-page">{error ? <><div className="alert error" role="alert">{error}</div><Link href="/learn">Back to the Academy</Link></> : <p className="muted">Loading lesson…</p>}</div>;
  }
  const following = lesson.next
    ? <Link className="tool-button primary-tool" href={lessonHref(lesson.next.id)}>Next: {lesson.next.title}</Link>
    : <Link className="tool-button primary-tool" href={`/learn/test/module/${lesson.module_id}`}>Take the module test</Link>;
  return (
    <div className="page-shell compact-page learn-page">
      <p className="small"><Link href="/learn">Academy</Link> / <Link href={`/learn#${lesson.module_id}`}>{lesson.module_title}</Link></p>
      <div className="list-head">
        <h1>{lesson.title}</h1>
        {lesson.own && <Link className="tool-button" href={`/learn/write?lesson=${lesson.id}`}>Edit lesson</Link>}
      </div>
      <p className="muted small">
        {lesson.minutes} min{lesson.own ? " · Your brewery's lesson" : ` · ${LEVELS[lesson.level]}`}
        {lesson.audience === "pro" ? " · Commercial brewing" : ""}
        {lesson.checked ? ` · ${lesson.own ? "Updated" : "Facts checked"} ${new Date(`${lesson.checked}T12:00`).toLocaleDateString()}` : ""}
        {lesson.status === "done" ? " · Done ✓" : ""}
      </p>
      {lesson.status === "updated" && <div className="alert" role="status">This lesson changed since you passed it. Read it again and retake the check.</div>}
      <article className="card compact-card">
        {lesson.takeaways.length > 0 && <ul className="takeaways" aria-label="Key points">{lesson.takeaways.map((line) => <li key={line}>{line}</li>)}</ul>}
        <LessonText body={lesson.body} />
        {(lesson.home || lesson.pro) && (
          <dl className="lesson-notes">
            {lesson.home && <div><dt>At home</dt><dd>{lesson.home}</dd></div>}
            {lesson.pro && <div><dt>In a commercial brewery</dt><dd>{lesson.pro}</dd></div>}
          </dl>
        )}
        {lesson.practice && <p><strong>Try it:</strong> {lesson.practice.href ? <Link href={lesson.practice.href}>{lesson.practice.text}</Link> : lesson.practice.text}</p>}
        {lesson.sources.length > 0 && (
          <p className="small muted">Sources: {lesson.sources.map((source, index) => (
            <span key={source.title}>{index > 0 && "; "}{source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : source.title}</span>
          ))}</p>
        )}
      </article>
      <section className="card compact-card" aria-labelledby="check-heading">
        <h2 id="check-heading" className="compact-title">Check what you know</h2>
        {checking
          ? <TestRunner kind="lesson" subject={lesson.id} onFinished={reload} after={following} />
          : <>
              <p className="muted">{lesson.score ? `Your best: ${lesson.score.correct} of ${lesson.score.out_of} right.` : "A few questions on this lesson, with the reasons after you answer."}</p>
              <div className="button-row">
                <button type="button" className="tool-button primary-tool" onClick={() => setChecking(true)}>{lesson.score ? "Take it again" : "Start the check"}</button>
                {lesson.status === "done" && following}
              </div>
            </>}
      </section>
    </div>
  );
}
