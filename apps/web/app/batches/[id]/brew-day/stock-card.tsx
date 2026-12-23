"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import { clientStorage, loadUnits } from "@/lib/settings";
import { formatStock, shoppingList, type BatchStock } from "@/lib/stock";
import { InfoTip } from "@/app/components/info-tip";

/** What the recipe needs against the shelf, and taking it out of stock for this batch. */
export function StockCard({ batchId }: { batchId: string }) {
  const [stock, setStock] = useState<BatchStock>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [units] = useState(() => loadUnits(clientStorage()));

  useEffect(() => {
    apiFetch<BatchStock>(`/lab/batches/${batchId}/stock`).then(setStock).catch((cause: Error) => setError(cause.message));
  }, [batchId]);

  async function act(action: "take" | "undo") {
    setError("");
    setBusy(true);
    try {
      setStock(await apiFetch<BatchStock>(`/lab/batches/${batchId}/stock/${action}`, { method: "POST" }));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!stock) return error ? <div className="alert error" role="alert">{error}</div> : null;
  const short = stock.lines.filter((line) => Number(line.short) > 0);
  const tracked = stock.lines.some((line) => Number(line.on_hand) !== 0 || Number(line.taken) > 0);
  const list = shoppingList(stock.lines, units);

  return (
    <section className="card bd-phase stock-card" aria-labelledby="stock-heading">
      <h2 id="stock-heading">Ingredients from stock <InfoTip topic="stockCard" label="ingredients from stock" /></h2>
      {stock.taken ? (
        <>
          <p>Taken from stock for this batch. <Link href="/stock">See inventory</Link></p>
          <ul className="bd-items stock-lots">
            {stock.lines.filter((line) => Number(line.taken) > 0).map((line) => (
              <li key={line.ingredient_id}>
                {formatStock(line.taken, line, units)} {line.name}
                {line.lots && line.lots.length > 0 && <span className="muted"> from {line.lots.map((lot) => `${lot.lot_code} (${formatStock(lot.amount, line, units)})`).join(", ")}</span>}
              </li>
            ))}
          </ul>
        </>
      ) : !tracked ? (
        <p className="muted">None of this recipe&apos;s ingredients are in your <Link href="/stock">stock</Link> yet. Count what you have there to get a shopping list here.</p>
      ) : short.length === 0 ? (
        <p>You have everything this recipe needs.</p>
      ) : (
        <>
          <p><strong>Short of {short.length}:</strong></p>
          <ul className="bd-items">
            {short.map((line) => (
              <li key={line.ingredient_id}>{formatStock(line.short, line, units)} {line.name} <span className="muted">(have {formatStock(Math.max(0, Number(line.on_hand)), line, units)})</span></li>
            ))}
          </ul>
        </>
      )}
      <div className="button-row">
        {!stock.taken && tracked && (
          <button type="button" className="tool-button primary-tool" disabled={busy} onClick={() => act("take")}>Take from stock</button>
        )}
        {stock.taken && <button type="button" className="tool-button" disabled={busy} onClick={() => act("undo")}>Undo: put it back</button>}
        {!stock.taken && list && (
          <button type="button" className="tool-button" onClick={() => navigator.clipboard?.writeText(list).then(() => setCopied(true))}>{copied ? "Copied" : "Copy shopping list"}</button>
        )}
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
    </section>
  );
}
