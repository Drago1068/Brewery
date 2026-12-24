"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import { lessonHref, type SuggestedLesson } from "@/lib/academy";

/** What the recipe editor sends while the recipe is still being designed. */
export type LearnDraft = {
  ingredients: object[];
  style_name: string | null;
  og?: number;
  abv?: number;
  srm?: number;
  ibu?: number;
  ferment_c?: number;
  water_target: boolean;
};

/** Academy lessons that fit this recipe or this step of the brew, with the key points readable in
 * place. Lessons open in a new tab where leaving the page would lose edits or silence timers. */
export function LearnCard({ path, draft, title, newTab = false }: {
  path: string;
  draft?: LearnDraft;
  title: string;
  newTab?: boolean;
}) {
  const [lessons, setLessons] = useState<SuggestedLesson[]>([]);
  const body = draft && JSON.stringify(draft);
  useEffect(() => {
    let current = true;
    // A draft changes with every key pressed; ask once it rests.
    const timer = window.setTimeout(() => {
      apiFetch<SuggestedLesson[]>(`/academy/for/${path}`, body ? { method: "POST", body } : undefined)
        .then((found) => { if (current) setLessons(found); })
        .catch(() => undefined); // Only a hint: the page works without it.
    }, body ? 800 : 0);
    return () => { current = false; window.clearTimeout(timer); };
  }, [path, body]);

  if (lessons.length === 0) return null;
  const tab = newTab ? { target: "_blank", rel: "noopener" } : {};
  return (
    <details className="card compact-card learn-card">
      <summary><strong>{title}</strong> <span className="muted small">{lessons[0].title}{lessons.length > 1 ? ` +${lessons.length - 1}` : ""}</span></summary>
      <ul>
        {lessons.map((lesson) => (
          <li key={lesson.id}>
            <Link href={lessonHref(lesson.id)} {...tab}>{lesson.title}</Link>
            <span className="muted small"> {lesson.minutes} min{lesson.status === "done" ? " · ✓ Done" : ""}</span>
            <p className="small muted">{lesson.why}</p>
            <ul className="takeaways">{lesson.takeaways.map((line) => <li key={line}>{line}</li>)}</ul>
          </li>
        ))}
      </ul>
    </details>
  );
}
