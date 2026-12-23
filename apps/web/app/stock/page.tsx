"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { clientStorage, loadUnits } from "@/lib/settings";
import { NO_PLACE, STOCK_TABS, formatPrice, formatStock, inPlace, keySpecs, lowStock, stockValue, visibleRows, type StockRow } from "@/lib/stock";
import { InfoTip } from "@/app/components/info-tip";

import { BeerSmithUpload } from "./beersmith-upload";

const PAGE = 100;

/** Ingredient inventory like BeerSmith's: a tab per type, brand, key specs, what is on hand and the price. */
export default function StockPage() {
  const router = useRouter();
  const [rows, setRows] = useState<StockRow[]>();
  const [tab, setTab] = useState(STOCK_TABS[0].key);
  const [search, setSearch] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [place, setPlace] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const [error, setError] = useState("");
  const [units] = useState(() => loadUnits(clientStorage()));
  const [note, setNote] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    apiFetch<StockRow[]>("/stock")
      .then(setRows)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load your inventory.");
      });
  }, [router, reload]);

  if (!rows) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading inventory…</p>}</div>;

  const low = lowStock(rows);
  const lowTab = tab === "low";
  const current = STOCK_TABS.find((item) => item.key === tab) ?? STOCK_TABS[0];
  const inTab = (row: StockRow) => (lowTab ? Boolean(row.low) : current.categories.includes(row.category));
  const counts = Object.fromEntries(STOCK_TABS.map((item) => [item.key, rows.filter((row) => item.categories.includes(row.category) && Number(row.on_hand) > 0).length]));
  const shown = (lowTab ? (search ? visibleRows(low, search) : low) : visibleRows(rows.filter(inTab), search, showAll)).filter((row) => inPlace(row, place));
  const places = [...new Set(rows.flatMap((row) => row.locations ?? []))].sort((a, b) => a.localeCompare(b));
  const inStock = rows.filter((row) => Number(row.on_hand) > 0);
  const value = stockValue(inStock);

  return (
    <div className="page-shell compact-page stock-page">
      <div className="list-head">
        <h1>
          Inventory <InfoTip topic="stock" label="inventory" /> <span className="muted">{inStock.length} in stock{value > 0 ? ` · worth $${value.toFixed(0)}` : ""}</span>
        </h1>
        <div className="list-actions">
          <Link className="tool-button primary-tool" href="/stock/purchase">Add purchase</Link>
          <Link className="tool-button" href="/stock/new">Add ingredient</Link>
          <Link className="tool-button" href="/stock/places">Storage</Link>
          <Link className="tool-button" href="/recipes/from-stock">What can I brew?</Link>
          <BeerSmithUpload onDone={(message) => { setNote(message); setReload((n) => n + 1); }} />
        </div>
      </div>
      {note && <p className={note.startsWith("Import failed") ? "field-error" : "ok-text"} role="status">{note}</p>}
      {inStock.length === 0 && (
        <section className="card empty-inventory">
          <h2>No inventory yet</h2>
          <p>Bring in what BeerSmith has on hand:</p>
          <ol>
            <li>Click <strong>Update from BeerSmith</strong> (top right).</li>
            <li>Pick your BeerSmith backup <strong>.zip</strong>, or the Grain, Hops, Yeast and Misc <strong>.bsmx</strong> files.</li>
            <li>A green line appears under the title and the tabs fill up. Only ingredient amounts and prices come in; recipes are not touched.</li>
          </ol>
          <p className="muted small">Or add things by hand: Add purchase for what you bought, Add ingredient for something new.</p>
        </section>
      )}
      {low.length > 0 && !lowTab && (
        <button type="button" className="low-banner" onClick={() => { setTab("low"); setLimit(PAGE); }}>
          {low.length} {low.length === 1 ? "ingredient is" : "ingredients are"} at or below the alert level: {low.slice(0, 4).map((row) => row.name).join(", ")}{low.length > 4 ? "…" : ""}. Show them
        </button>
      )}
      <div className="tab-bar" role="tablist" aria-label="Ingredient types">
        {STOCK_TABS.map((item) => (
          <button key={item.key} type="button" role="tab" aria-selected={tab === item.key} className={tab === item.key ? "active" : ""} onClick={() => { setTab(item.key); setLimit(PAGE); }}>
            {item.label}{counts[item.key] ? ` ${counts[item.key]}` : ""}
          </button>
        ))}
        <button type="button" role="tab" aria-selected={lowTab} className={lowTab ? "active" : ""} onClick={() => { setTab("low"); setLimit(PAGE); }}>
          Low stock{low.length ? ` ${low.length}` : ""}
        </button>
      </div>
      <div className="list-filters stock-filters">
        <input type="search" placeholder="Find by name, brand, source or place" value={search} onChange={(event) => { setSearch(event.target.value); setLimit(PAGE); }} aria-label="Find an ingredient" />
        {places.length > 0 && (
          <select aria-label="Storage place" value={place} onChange={(event) => { setPlace(event.target.value); setLimit(PAGE); }}>
            <option value="">All storage places</option>
            {places.map((name) => <option key={name} value={name}>{name}</option>)}
            <option value={NO_PLACE}>No place set</option>
          </select>
        )}
        <label className="check-label">
          <input type="checkbox" checked={showAll} onChange={(event) => { setShowAll(event.target.checked); setLimit(PAGE); }} /> Whole library
        </label>
      </div>
      <div className="recipe-table stock-table">
        <div className="stock-line recipe-row-head" aria-hidden="true">
          <span>Name</span><span>Brand</span><span>Source</span><span>Kept in</span><span>Specs</span><span className="num">In stock</span><span className="num">Price</span>
        </div>
        {shown.length === 0 && (
          <div className="empty-row">
            {lowTab ? "Nothing is low. Open an ingredient and tap Low-stock alert to set the amount that should warn you." : search || place ? "Nothing in this tab matches." : showAll ? "No ingredients of this type yet." : "Nothing of this type in stock. Tap Add purchase to put something in."}
          </div>
        )}
        {shown.slice(0, limit).map((row) => (
          <Link key={row.ingredient_id} href={`/stock/${row.ingredient_id}`} className="stock-line">
            <strong className="name">{row.name}{row.low && <span className="low-badge">Low</span>}</strong>
            <span className="brand">{row.manufacturer ?? ""}</span>
            <span className="source">{row.source ?? ""}</span>
            <span className="place">{(row.locations ?? []).join(", ")}</span>
            <span className="specs">{keySpecs(row, units)}</span>
            <span className={Number(row.on_hand) < 0 ? "num stock-amount low" : Number(row.on_hand) > 0 ? "num stock-amount" : "num muted"}>{formatStock(row.on_hand, row, units)}</span>
            <span className="num price">{formatPrice(row.price_per_unit, row, units)}</span>
          </Link>
        ))}
      </div>
      {shown.length > limit && (
        <button type="button" className="tool-button" onClick={() => setLimit(limit + PAGE)}>Show more ({shown.length - limit} left)</button>
      )}
    </div>
  );
}
