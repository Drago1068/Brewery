"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { clientStorage, loadUnits } from "@/lib/settings";
import { STOCK_TABS, formatPrice, formatStock, keySpecs, stockValue, visibleRows, type StockRow } from "@/lib/stock";
import { InfoTip } from "@/app/components/info-tip";

const PAGE = 100;

/** Ingredient inventory like BeerSmith's: a tab per type, brand, key specs, what is on hand and the price. */
export default function StockPage() {
  const router = useRouter();
  const [rows, setRows] = useState<StockRow[]>();
  const [tab, setTab] = useState(STOCK_TABS[0].key);
  const [search, setSearch] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  const [error, setError] = useState("");
  const [units] = useState(() => loadUnits(clientStorage()));

  useEffect(() => {
    apiFetch<StockRow[]>("/stock")
      .then(setRows)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load your inventory.");
      });
  }, [router]);

  if (!rows) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading inventory…</p>}</div>;

  const current = STOCK_TABS.find((item) => item.key === tab) ?? STOCK_TABS[0];
  const inTab = (row: StockRow) => current.categories.includes(row.category);
  const counts = Object.fromEntries(STOCK_TABS.map((item) => [item.key, rows.filter((row) => item.categories.includes(row.category) && Number(row.on_hand) > 0).length]));
  const shown = visibleRows(rows.filter(inTab), search, showAll);
  const inStock = rows.filter((row) => Number(row.on_hand) > 0);
  const value = stockValue(inStock);

  return (
    <div className="page-shell compact-page stock-page">
      <div className="list-head">
        <h1>
          Inventory <InfoTip topic="stock" label="inventory" /> <span className="muted">{inStock.length} in stock{value > 0 ? ` · worth $${value.toFixed(0)}` : ""}</span>
        </h1>
      </div>
      <div className="tab-bar" role="tablist" aria-label="Ingredient types">
        {STOCK_TABS.map((item) => (
          <button key={item.key} type="button" role="tab" aria-selected={tab === item.key} className={tab === item.key ? "active" : ""} onClick={() => { setTab(item.key); setLimit(PAGE); }}>
            {item.label}{counts[item.key] ? ` ${counts[item.key]}` : ""}
          </button>
        ))}
      </div>
      <div className="list-filters stock-filters">
        <input type="search" placeholder="Find by name or brand" value={search} onChange={(event) => { setSearch(event.target.value); setLimit(PAGE); }} aria-label="Find an ingredient" />
        <label className="check-label">
          <input type="checkbox" checked={showAll} onChange={(event) => { setShowAll(event.target.checked); setLimit(PAGE); }} /> Whole library
        </label>
      </div>
      <div className="recipe-table stock-table">
        <div className="stock-line recipe-row-head" aria-hidden="true">
          <span>Name</span><span>Brand</span><span>Specs</span><span className="num">In stock</span><span className="num">Price</span>
        </div>
        {shown.length === 0 && (
          <div className="empty-row">
            {search ? "No ingredient by that name in this tab." : showAll ? "No ingredients of this type yet." : "Nothing of this type in stock. Tick Whole library to find an ingredient, open it, and tap Receive a lot."}
          </div>
        )}
        {shown.slice(0, limit).map((row) => (
          <Link key={row.ingredient_id} href={`/stock/${row.ingredient_id}`} className="stock-line">
            <strong className="name">{row.name}</strong>
            <span className="brand">{row.manufacturer ?? ""}</span>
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
