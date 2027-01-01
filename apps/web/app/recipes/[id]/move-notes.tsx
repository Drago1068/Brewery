import type { ReactNode } from "react";

import type { Ingredient } from "@/lib/designer";
import { amountChanges } from "@/lib/recipeAdjust";
import type { EditLine } from "@/lib/recipeEdit";

/** What the sliders changed, with the amounts before and after, and buttons to go back. */
export function MoveNotes({ title, notes, before, lines, catalog, children }: {
  title: string;
  notes: string[];
  before: Record<string, string>[];
  lines: EditLine[];
  catalog: Map<string, Ingredient>;
  children: ReactNode;
}) {
  const changes = amountChanges(before, lines);
  return (
    <section className="card compact-card adjustments" aria-label="What the sliders changed" aria-live="polite">
      <div className="adjust-head"><strong>{title}</strong><div className="adjust-actions">{children}</div></div>
      {notes.map((note, index) => <p key={index}>{note}</p>)}
      {changes.length > 0 && (
        <ul>
          {changes.map(({ line, before: first }) => (
            <li key={line.key}><span>{catalog.get(line.ingredient_id)?.name ?? "Ingredient"}</span><span>{first} → <strong>{line.amount} {line.display_unit}</strong></span></li>
          ))}
        </ul>
      )}
    </section>
  );
}
