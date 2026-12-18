"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { clientStorage, loadUnits } from "@/lib/settings";
import { CATEGORY_LABELS, formatStock, fromCanonical, inputUnit, toCanonical, visibleRows, type StockRow } from "@/lib/stock";

type Mode = "count" | "add";

/** What is on the shelf. Count it, or add what you bought; brewing a batch takes it out. */
export default function StockPage() {
  const router = useRouter();
  const [rows, setRows] = useState<StockRow[]>();
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState<string>();
  const [mode, setMode] = useState<Mode>("count");
  const [amount, setAmount] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [units] = useState(() => loadUnits(clientStorage()));

  useEffect(() => {
    apiFetch<StockRow[]>("/stock")
      .then(setRows)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load your stock.");
      });
  }, [router]);

  function edit(row: StockRow, next: Mode) {
    setOpen(row.ingredient_id);
    setMode(next);
    setAmount(next === "count" && Number(row.on_hand) > 0 ? fromCanonical(row.on_hand, row, units) : "");
    setError("");
  }

  async function save(event: FormEvent, row: StockRow) {
    event.preventDefault();
    setError("");
    try {
      const body = { mode, amount: toCanonical(amount, row, units) };
      setBusy(true);
      const saved = await apiFetch<StockRow>(`/stock/${row.ingredient_id}`, { method: "POST", body: JSON.stringify(body) });
      setRows((current) => current?.map((item) => (item.ingredient_id === saved.ingredient_id ? { ...item, on_hand: String(saved.on_hand) } : item)));
      setOpen(undefined);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!rows) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading stock…</p>}</div>;
  const shown = visibleRows(rows, search);
  const groups = Object.keys(CATEGORY_LABELS).filter((key) => shown.some((row) => row.category === key));
  const inStock = rows.filter((row) => Number(row.on_hand) > 0).length;

  return (
    <div className="page-shell compact-page stock-page">
      <div className="list-head">
        <h1>Stock <span className="muted">{inStock} in stock</span></h1>
      </div>
      <input className="stock-search" type="search" placeholder="Find an ingredient to add or count" value={search} onChange={(event) => setSearch(event.target.value)} aria-label="Find an ingredient" />
      {shown.length === 0 && (
        <p className="muted">{search ? "No ingredient by that name. Ingredients come from your recipes." : "Nothing in stock yet. Search for an ingredient above and tap Count or Bought."}</p>
      )}
      {groups.map((group) => (
        <section key={group} className="stock-group" aria-label={CATEGORY_LABELS[group]}>
          <h2 className="compact-title">{CATEGORY_LABELS[group]}</h2>
          <ul className="recipe-table stock-list">
            {shown.filter((row) => row.category === group).map((row) => {
              const low = Number(row.on_hand) < 0;
              return (
                <li key={row.ingredient_id} className="stock-row">
                  <div className="stock-main">
                    <strong>{row.name}</strong>
                    <span className={low ? "stock-amount low" : "stock-amount"}>{formatStock(row.on_hand, row, units)}</span>
                  </div>
                  {open === row.ingredient_id ? (
                    <form className="stock-form" onSubmit={(event) => save(event, row)}>
                      <div className="segmented two" role="radiogroup" aria-label="Count or bought">
                        <button type="button" role="radio" aria-checked={mode === "count"} className={mode === "count" ? "selected" : ""} onClick={() => edit(row, "count")}>I have</button>
                        <button type="button" role="radio" aria-checked={mode === "add"} className={mode === "add" ? "selected" : ""} onClick={() => edit(row, "add")}>I bought</button>
                      </div>
                      <label className="stock-input">
                        <input autoFocus inputMode="decimal" value={amount} onChange={(event) => setAmount(event.target.value)} aria-label={`${mode === "count" ? "Amount on hand" : "Amount bought"} in ${inputUnit(row, units).label}`} />
                        <span>{inputUnit(row, units).label}</span>
                      </label>
                      <div className="button-row">
                        <button className="tool-button primary-tool" disabled={busy}>Save</button>
                        <button type="button" className="tool-button" onClick={() => setOpen(undefined)}>Cancel</button>
                      </div>
                      {error && <p className="field-error" role="alert">{error}</p>}
                    </form>
                  ) : (
                    <div className="button-row">
                      <button type="button" className="tool-button" onClick={() => edit(row, "count")}>Count</button>
                      <button type="button" className="tool-button" onClick={() => edit(row, "add")}>Bought</button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}
