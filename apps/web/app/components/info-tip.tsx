"use client";

import { MouseEvent, useEffect, useId, useRef, useState } from "react";

import { LESSON_FOR, lessonHref } from "@/lib/academy";
import { INFO, type InfoKey } from "@/lib/info";

/** A small (i) button that opens a short explanation beside a title or field. */
export function InfoTip({ topic, label }: { topic: InfoKey; label?: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const lesson = LESSON_FOR[topic];
  const box = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (event: Event) => { if (!box.current?.contains(event.target as Node)) setOpen(false); };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", escape); };
  }, [open]);

  function toggle(event: MouseEvent) {
    // Inside <summary> or <label> the click must not also open the section or focus the field.
    event.preventDefault();
    event.stopPropagation();
    setOpen(!open);
  }

  return (
    <span className="info-tip" ref={box}>
      <button type="button" className="info-button" aria-label={`About ${label ?? topic}`} aria-expanded={open} aria-controls={id} onClick={toggle}>i</button>
      {open && <span id={id} role="note" className="info-pop">{INFO[topic]}{lesson && <> <a href={lessonHref(lesson)} target="_blank" rel="noopener">Learn more</a></>}</span>}
    </span>
  );
}
