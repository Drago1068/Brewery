"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { ApiError, apiFetch } from "@/lib/api";
import { clientStorage, loadUnits, type UnitSystem } from "@/lib/settings";
import { fromCanonical, inputUnit, keySpecs, toCanonical, visibleRows, type NeedLine, type StockOptions, type StockRow } from "@/lib/stock";

import { NewIngredientForm } from "../new-ingredient-form";

type Line = { key: number; item: StockRow; amount: string; cost: string; location: string; lot_code: string; best_by_date: string; alpha: string; made: string; expires: string };

let nextKey = 1;
function newLine(item: StockRow, amount = ""): Line {
  return { key: nextKey++, item, amount, cost: "", location: item.locations?.[0] ?? "", lot_code: "", best_by_date: "", alpha: "", made: "", expires: "" };
}

function today() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function lineBody(line: Line, units: UnitSystem) {
  const cost = line.cost.replace("$", "").trim();
  if (!line.amount.trim() || !(Number(line.amount) > 0)) throw new Error(`Enter how much ${line.item.name} you bought.`);
  if (cost && !Number.isFinite(Number(cost))) throw new Error(`The price of ${line.item.name} must be a number.`);
  return {
    ingredient_id: line.item.ingredient_id,
    amount: toCanonical(line.amount, line.item, units),
    cost: cost || null,
    location: line.location.trim() || null,
    lot_code: line.lot_code.trim() || null,
    best_by_date: line.best_by_date || null,
    hop_alpha_acid_percent: line.alpha.trim() || null,
    yeast_manufactured_date: line.made || null,
    yeast_expiration_date: line.expires || null,
  };
}

/** One order or shop visit with several ingredients. ?recipe=<version> starts with what that recipe is short of. */
export default function PurchasePage() {
  const router = useRouter();
  const [rows, setRows] = useState<StockRow[]>();
  const [options, setOptions] = useState<StockOptions>();
  const [units] = useState(() => loadUnits(clientStorage()));
  const [supplier, setSupplier] = useState("");
  const [bought, setBought] = useState(today);
  const [lines, setLines] = useState<Line[]>([]);
  const [recipe, setRecipe] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const version = new URLSearchParams(window.location.search).get("recipe");
    Promise.all([
      apiFetch<StockRow[]>("/stock"),
      apiFetch<StockOptions>("/stock/options"),
      version ? apiFetch<{ lines: NeedLine[] }>(`/recipe-versions/${version}/stock`) : null,
    ])
      .then(([stock, known, needs]) => {
        setRows(stock);
        setOptions(known);
        setRecipe(version);
        // Round up, so buying exactly what is shown covers the recipe.
        if (needs) setLines(needs.lines.filter((line) => Number(line.short) > 0).map((line) => newLine(line, String(Math.ceil(Number(fromCanonical(line.short, line, units)) * 100) / 100))));
      })
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load your ingredients.");
      });
  }, [router, units]);

  if (!rows || !options) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading…</p>}</div>;

  const matches = search.trim() ? visibleRows(rows, search).slice(0, 8) : [];
  const total = lines.reduce((sum, line) => sum + (Number(line.cost.replace("$", "")) || 0), 0);
  const patch = (key: number, change: Partial<Line>) => setLines((current) => current.map((line) => (line.key === key ? { ...line, ...change } : line)));

  function add(item: StockRow) {
    setLines((current) => [...current, newLine(item)]);
    setSearch("");
    setCreating(false);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const body = { supplier: supplier.trim() || null, purchase_date: bought || null, lines: lines.map((line) => lineBody(line, units)) };
      setBusy(true);
      await apiFetch("/stock/purchases", { method: "POST", body: JSON.stringify(body) });
      router.push(recipe ? `/recipes/${recipe}` : "/stock");
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="page-shell compact-page stock-page">
      <p className="crumb"><Link href="/stock">Inventory</Link></p>
      <div className="list-head"><h1>Add purchase <InfoTip topic="addPurchase" label="add purchase" /></h1></div>

      <form className="card lot-form" onSubmit={save} aria-label="Purchase">
        <div className="lot-fields">
          <label>Source<input list="purchase-sources" value={supplier} onChange={(event) => setSupplier(event.target.value)} placeholder="Shop or supplier" /></label>
          <label>Bought<input type="date" value={bought} onChange={(event) => setBought(event.target.value)} /></label>
        </div>
        <datalist id="purchase-sources">{options.suppliers.map((name) => <option key={name} value={name} />)}</datalist>
        <datalist id="purchase-places">{options.locations.map((name) => <option key={name} value={name} />)}</datalist>

        {lines.map((line) => {
          const unit = inputUnit(line.item, units).label;
          const name = line.item.name;
          return (
            <div className="purchase-line" key={line.key} role="group" aria-label={name}>
              <div className="purchase-name">
                <strong>{name}</strong>
                <button type="button" className="row-remove" aria-label={`Remove ${name}`} onClick={() => setLines((current) => current.filter((entry) => entry.key !== line.key))}>×</button>
              </div>
              <div className="lot-fields">
                <label>Amount ({unit})<input inputMode="decimal" value={line.amount} onChange={(event) => patch(line.key, { amount: event.target.value })} /></label>
                <label>Total price ($)<input inputMode="decimal" value={line.cost} onChange={(event) => patch(line.key, { cost: event.target.value })} /></label>
                <label>Kept in<input list="purchase-places" value={line.location} onChange={(event) => patch(line.key, { location: event.target.value })} placeholder="e.g. Freezer" /></label>
              </div>
              <details className="purchase-more">
                <summary>Lot code and dates</summary>
                <div className="lot-fields">
                  <label>Lot code<input value={line.lot_code} onChange={(event) => patch(line.key, { lot_code: event.target.value })} placeholder="From the bag" /></label>
                  {line.item.category === "HOP" && <label>Alpha acid % (this lot)<input inputMode="decimal" value={line.alpha} onChange={(event) => patch(line.key, { alpha: event.target.value })} /></label>}
                  {line.item.category === "YEAST" ? (
                    <>
                      <label>Made on<input type="date" value={line.made} onChange={(event) => patch(line.key, { made: event.target.value })} /></label>
                      <label>Expires<input type="date" value={line.expires} onChange={(event) => patch(line.key, { expires: event.target.value })} /></label>
                    </>
                  ) : <label>Best by<input type="date" value={line.best_by_date} onChange={(event) => patch(line.key, { best_by_date: event.target.value })} /></label>}
                </div>
              </details>
            </div>
          );
        })}

        <div className="picker" role="group" aria-label="Add an ingredient to this purchase">
          <div className="picker-search">
            <input type="search" aria-label="Find an ingredient" placeholder={lines.length ? "Add another ingredient…" : "What did you buy? Type a name…"} value={search} onChange={(event) => setSearch(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); if (matches[0]) add(matches[0]); } }} />
            <button type="button" className="tool-button" onClick={() => setCreating(!creating)}>{creating ? "Close" : "Not in the list"}</button>
          </div>
          {search.trim() && !creating && (
            <ul className="picker-results" aria-label="Matching ingredients">
              {matches.map((item) => (
                <li key={item.ingredient_id}>
                  <button type="button" onClick={() => add(item)}>
                    <strong>{item.name}</strong>
                    <span className="muted">{[item.manufacturer, item.source, keySpecs(item, units)].filter(Boolean).join(" · ")}</span>
                    <span className="picker-add" aria-hidden>+</span>
                  </button>
                </li>
              ))}
              {matches.length === 0 && <li className="muted small picker-empty">No match. Press Not in the list to add it.</li>}
            </ul>
          )}
        </div>
        {error && <p className="field-error" role="alert">{error}</p>}
        <div className="button-row">
          <button className="tool-button primary-tool" disabled={busy || lines.length === 0}>{busy ? "Saving…" : lines.length ? `Add ${lines.length} to inventory${total ? ` · $${total.toFixed(2)}` : ""}` : "Add to inventory"}</button>
          <Link className="tool-button" href={recipe ? `/recipes/${recipe}` : "/stock"}>Cancel</Link>
        </div>
      </form>

      {/* Outside the purchase form: a form can't hold another form. */}
      {creating && (
        <section aria-label="New ingredient">
          <h2 className="compact-title">New ingredient</h2>
          <NewIngredientForm key={search} name={search} options={options} units={units} withStock={false} onCancel={() => setCreating(false)} onCreated={(item) => { setRows((current) => [...(current ?? []), item]); add(item); }} />
        </section>
      )}
    </div>
  );
}
