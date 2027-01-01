import type { Ingredient } from "@/lib/designer";
import { METRIC_LABEL, amountChanges, type Press } from "@/lib/recipeAdjust";
import type { EditLine } from "@/lib/recipeEdit";

/** What the plus and minus buttons did since the page opened, with undo. */
export function Adjustments({ presses, lines, catalog, onUndo }: { presses: Press[]; lines: EditLine[]; catalog: Map<string, Ingredient>; onUndo: () => void }) {
  if (!presses.length) return null;
  const last = presses[presses.length - 1];
  const changes = amountChanges(presses, lines);
  return (
    <section className="card compact-card adjustments" aria-label="What the buttons changed" aria-live="polite">
      <div className="adjust-head">
        <p><strong>{METRIC_LABEL[last.metric]} {last.direction === "up" ? "+" : "−"}</strong> {last.explanation}.</p>
        <button type="button" className="tool-button" onClick={onUndo}>Undo</button>
      </div>
      {changes.length > 0 && (
        <ul>
          {changes.map((change) => {
            const line = lines.find((entry) => entry.key === change.key);
            return <li key={change.key}><span>{catalog.get(line?.ingredient_id ?? "")?.name ?? "Ingredient"}</span> <span>{change.before} → <strong>{change.after} {change.unit}</strong></span></li>;
          })}
        </ul>
      )}
      <p className="small muted">{presses.length} press{presses.length === 1 ? "" : "es"} so far. Nothing is saved until you save a new version.</p>
    </section>
  );
}
