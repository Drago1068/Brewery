import type { ReactNode } from "react";

import type { Ingredient } from "@/lib/designer";
import type { EditLine } from "@/lib/recipeEdit";

/** What the sliders changed, with buttons for what to do next. */
export function MoveNotes({ title, notes, changes = [], catalog, footer, children }: {
  title: string;
  notes: string[];
  changes?: { line: EditLine; before: string }[];
  catalog?: Map<string, Ingredient>;
  footer?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card compact-card adjustments" aria-label="What the sliders changed" aria-live="polite">
      <div className="adjust-head"><strong>{title}</strong><div className="adjust-actions">{children}</div></div>
      {notes.map((note, index) => <p key={index}>{note}</p>)}
      {changes.length > 0 && (
        <ul>
          {changes.map(({ line, before: first }) => (
            <li key={line.key}><span>{catalog?.get(line.ingredient_id)?.name ?? "Ingredient"}</span><span>{first} → <strong>{line.amount} {line.display_unit}</strong></span></li>
          ))}
        </ul>
      )}
      {footer}
    </section>
  );
}
