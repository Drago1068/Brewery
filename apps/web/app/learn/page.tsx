"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { InfoTip } from "@/app/components/info-tip";
import { apiFetch } from "@/lib/api";
import {
  LEVELS,
  STATUS_LABEL,
  findLessons,
  forgetOpenTests,
  hasProgress,
  lessonHref,
  progressOf,
  skillsHref,
  type AcademyModule,
  type LessonBrief,
  type Overview,
  type TeamMember,
} from "@/lib/academy";

import { useAcademy } from "./use-academy";

export default function Academy() {
  const { data, error, reload } = useAcademy<Overview>("/academy");
  const [search, setSearch] = useState("");

  if (!data) return <div className="page-shell compact-page learn-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading the Academy…</p>}</div>;
  const progress = progressOf(data.modules);
  const started = progress.done > 0 || progress.passed > 0;
  const found = findLessons(data.modules, search);
  return (
    <div className="page-shell compact-page learn-page">
      <div className="list-head">
        <h1>Academy <InfoTip topic="academy" label="the Academy" /></h1>
        <Link className="tool-button" href="/learn/write">+ Add a lesson</Link>
      </div>

      <div className="vitals learn-vitals" aria-label="Your progress">
        <div><span>Lessons</span><strong>{progress.done}/{progress.lessons}</strong></div>
        <div><span>Modules passed</span><strong>{progress.passed}/{progress.modules}</strong></div>
        <div><span>Course exam</span><strong>{data.exam ? `${data.exam.percent}%` : "–"}</strong></div>
        <div><span>Remembered<InfoTip topic="academyRetention" label="remembered" /></span><strong>{data.retention ? `${data.retention.percent}%` : "–"}</strong></div>
      </div>

      <div className="learn-top">
        {data.next && (
          <section className="card compact-card" aria-label="Next lesson">
            <div className="eyebrow">{data.next.why}</div>
            <h2>{data.next.title}</h2>
            <p className="muted">{data.next.module_title} · {data.next.minutes} min</p>
            <div className="button-row">
              <Link className="tool-button primary-tool" href={lessonHref(data.next.id)}>{started ? "Continue" : "Start"}</Link>
              {!data.placement && <Link className="tool-button" href="/learn/placement">Find my level first</Link>}
            </div>
          </section>
        )}
        <section className="card compact-card" aria-label="Review">
          <div className="eyebrow">Keep it fresh <InfoTip topic="academyReview" label="review" /></div>
          <h2>{data.review_due ? `${data.review_due} question${data.review_due === 1 ? "" : "s"} to review` : "Nothing to review"}</h2>
          <p className="muted">{data.review_due ? "About a minute for every three." : "Questions you have answered come back here just before you would forget them."}</p>
          {data.review_due > 0 && <div className="button-row"><Link className="tool-button primary-tool" href="/learn/test/review/review">Review now</Link></div>}
        </section>
      </div>

      <section className="card compact-card" aria-labelledby="skills-heading">
        <div className="list-head">
          <div>
            <h2 id="skills-heading" className="compact-title">Practical skills <InfoTip topic="skills" label="practical skills" /></h2>
            <p className="muted">{progress.skillsShown} of {progress.skills} signed off. Show a brewer that you can do it, not only answer questions about it.</p>
          </div>
          <Link className="tool-button" href={skillsHref()}>See the skills</Link>
        </div>
      </section>

      {data.news.length > 0 && (
        <section className="card compact-card" aria-label="New and updated">
          <h2 className="compact-title">New and updated</h2>
          <ul className="lesson-list">{data.news.slice(0, 3).map((lesson) => <LessonRow key={lesson.id} lesson={lesson} />)}</ul>
        </section>
      )}

      <section aria-labelledby="course-heading">
        <div className="list-head">
          <h2 id="course-heading">The course</h2>
          <input type="search" aria-label="Find a lesson" placeholder="Find a lesson" value={search} onChange={(event) => setSearch(event.target.value)} />
        </div>
        {found.length === 0 && <p className="muted">No lesson matches. Missing a topic? <Link href="/learn/write">Add it yourself</Link>.</p>}
        {found.map((module) => <ModuleCard key={module.id} module={module} open={search.trim() !== "" || module.id === data.next?.module_id} />)}
      </section>

      <section className="card compact-card" aria-labelledby="exam-heading">
        <div className="list-head">
          <div>
            <h2 id="exam-heading" className="compact-title">Course exam</h2>
            <p className="muted">{data.exam ? `Your best: ${data.exam.percent}%${data.exam.passed ? ", passed" : ""}. Retake it now and then to see what has slipped.` : "Three questions from every module. Take it at any time, also at the start, to see where you stand."}</p>
          </div>
          <Link className="tool-button" href="/learn/test/exam/course">{data.exam ? "Take it again" : "Take the exam"}</Link>
        </div>
        <p className="small muted">{data.placement ? <>Placement quiz: {data.placement.level}. <Link href="/learn/placement">See your study plan</Link></> : <Link href="/learn/placement">Placement quiz: find your level in 24 questions</Link>}</p>
      </section>

      {/* A new key after a reset, so the table shows the new numbers. */}
      {data.can_see_team && <Team key={String(hasProgress(data))} />}

      {hasProgress(data) && <ResetProgress onReset={reload} />}
    </div>
  );
}

function LessonRow({ lesson }: { lesson: LessonBrief }) {
  const tags = [lesson.own ? "Yours" : LEVELS[lesson.level], lesson.audience === "pro" ? "Commercial" : ""].filter(Boolean);
  return (
    <li>
      <Link href={lessonHref(lesson.id)}>{lesson.title}</Link>
      <span className="muted small">{lesson.minutes} min · {tags.join(" · ")}</span>
      <span className={`lesson-status ${lesson.status}`}>{lesson.status === "done" ? "✓ Done" : STATUS_LABEL[lesson.status]}</span>
    </li>
  );
}

function ModuleCard({ module, open }: { module: AcademyModule; open: boolean }) {
  const done = module.lessons.filter((lesson) => lesson.status === "done" || lesson.status === "updated").length;
  // The link from a lesson back to its module opens it.
  const [linked, setLinked] = useState(false);
  useEffect(() => {
    if (window.location.hash !== `#${module.id}`) return;
    const frame = window.requestAnimationFrame(() => {
      setLinked(true);
      document.getElementById(module.id)?.scrollIntoView();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [module.id]);
  return (
    <details id={module.id} className="card compact-card module-card" key={String(open || linked)} open={open || linked}>
      <summary>
        <strong>{module.title}{module.audience === "pro" ? <span className="muted"> · commercial brewing</span> : ""}</strong>
        <span className="muted small">{module.test?.passed ? `✓ Passed ${module.test.percent}%` : `${done}/${module.lessons.length} lessons`}</span>
      </summary>
      <p className="muted small">{module.summary}</p>
      <ul className="lesson-list">{module.lessons.map((lesson) => <LessonRow key={lesson.id} lesson={lesson} />)}</ul>
      <div className="button-row"><Link className="tool-button" href={`/learn/test/module/${module.id}`}>Module test{module.test ? ` · best ${module.test.percent}%` : ""}</Link>{module.skills > 0 && <Link className="tool-button" href={`${skillsHref()}#${module.id}`}>Skills · {module.skills_shown}/{module.skills}</Link>}</div>
    </details>
  );
}

/** Starts the course over for the person signed in, after a second press. */
function ResetProgress({ onReset }: { onReset: () => Promise<void> }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function reset() {
    setBusy(true); setError("");
    try {
      await apiFetch("/academy/progress", { method: "DELETE" });
      forgetOpenTests(window.sessionStorage);
      window.scrollTo({ top: 0 });
      await onReset();
    } catch (reason) {
      setError((reason as Error).message);
      setBusy(false);
    }
  }

  if (!asking) return <button type="button" className="tool-button danger" onClick={() => setAsking(true)}>Reset my progress</button>;
  return (
    <div className="card compact-card" role="alertdialog" aria-label="Reset my progress">
      <h2 className="compact-title">Start the course over?</h2>
      <p>This clears your completed lessons, test and exam scores, reviews and placement result, in every brewery you open. It can&apos;t be undone. Signed-off skills, lessons your brewery added and other people&apos;s progress stay.</p>
      {error && <p className="field-error" role="alert">{error}</p>}
      <div className="button-row">
        <button type="button" className="tool-button danger-solid" disabled={busy} onClick={reset}>{busy ? "Resetting…" : "Reset my progress"}</button>
        <button type="button" className="tool-button" disabled={busy} onClick={() => setAsking(false)}>Keep my progress</button>
      </div>
    </div>
  );
}

/** Everyone in the brewery, for the person who manages it. Hidden while there is only one. */
function Team() {
  const [team, setTeam] = useState<TeamMember[]>([]);
  useEffect(() => { apiFetch<TeamMember[]>("/academy/team").then(setTeam).catch(() => undefined); }, []);
  if (team.length < 2) return null;
  return (
    <section className="card compact-card" aria-labelledby="team-heading">
      <h2 id="team-heading" className="compact-title">Your team <InfoTip topic="academyTeam" label="your team" /></h2>
      <div className="lesson-table"><table>
        <thead><tr><th>Name</th><th>Lessons</th><th>Modules</th><th>Skills</th><th>Exam</th><th>Remembered</th><th>Last active</th></tr></thead>
        <tbody>{team.map((person) => (
          <tr key={person.id}>
            <td>{person.name}</td>
            <td>{person.lessons_done}/{person.lessons}</td>
            <td title={person.modules_passed.join(", ")}>{person.modules_passed.length}/{person.modules}</td>
            <td><Link href={skillsHref(person.id)} aria-label={`${person.name}'s skills: ${person.skills_shown} of ${person.skills}`}>{person.skills_shown}/{person.skills}</Link></td>
            <td>{person.exam ? `${person.exam.percent}%` : "–"}</td>
            <td>{person.retention ? `${person.retention.percent}%` : "–"}</td>
            <td>{person.last_active ? new Date(person.last_active).toLocaleDateString() : "–"}</td>
          </tr>
        ))}</tbody>
      </table></div>
    </section>
  );
}
