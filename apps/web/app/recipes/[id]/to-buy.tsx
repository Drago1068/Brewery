"use client";

import Link from "next/link";
import { useState } from "react";

import { InfoTip } from "@/app/components/info-tip";
import type { UnitSystem } from "@/lib/settings";
import { buyCost, formatStock, needSummary, shoppingList, type NeedLine } from "@/lib/stock";

/** One line under the recipe numbers: what is on hand and what is missing. */
export function BuyStrip({ lines, units, onOpen }: { lines: NeedLine[]; units: UnitSystem; onOpen: () => void }) {
  const { have, missing } = needSummary(lines);
  if (missing.length === 0) return <p className="buy-strip ok" role="status">You have everything for this recipe.</p>;
  const names = missing.slice(0, 3).map((line) => `${formatStock(line.short, line, units)} ${line.name}`).join(", ");
  return (
    <button type="button" className="buy-strip" onClick={onOpen}>
      <span>You have {have} of {lines.length} ingredients. To buy: {names}{missing.length > 3 ? ` and ${missing.length - 3} more` : ""}.</span> <strong>See list</strong>
    </button>
  );
}

/** What the recipe needs against the inventory, with a shopping list and a way to book the purchase. */
export function ToBuyTab({ lines, units, versionId }: { lines: NeedLine[] | undefined; units: UnitSystem; versionId: string }) {
  const [copied, setCopied] = useState(false);
  if (!lines) return <section className="card compact-card"><p className="muted">Checking your inventory…</p></section>;
  const { missing, cost, unpriced } = needSummary(lines);
  const total = buyCost(cost, unpriced, missing.length);
  const copy = () => navigator.clipboard?.writeText(shoppingList(lines, units)).then(() => setCopied(true));
  return (
    <section className="card compact-card" aria-label="Inventory for this recipe">
      <h3 className="process-heading">Have and need <InfoTip topic="toBuy" label="what to buy" /></h3>
      {lines.length === 0 ? <p className="muted">This recipe has no ingredients yet.</p> : (
        <div className="need-table" role="table" aria-label="Ingredients needed">
          <div className="need-row need-head" role="row"><span role="columnheader">Ingredient</span><span role="columnheader">Need</span><span role="columnheader">Have</span><span role="columnheader">Buy</span></div>
          {lines.map((line) => {
            const short = Number(line.short) > 0;
            const where = [line.locations?.length ? `in ${line.locations.join(", ")}` : "", short && line.source ? `buy from ${line.source}` : ""].filter(Boolean).join(" · ");
            return (
              <div className={short ? "need-row short" : "need-row"} role="row" key={line.ingredient_id}>
                <span role="cell"><Link href={`/stock/${line.ingredient_id}`}>{line.name}</Link>{where && <small className="muted">{where}</small>}</span>
                <span role="cell" className="num">{formatStock(line.needed, line, units)}</span>
                <span role="cell" className="num">{formatStock(Math.max(0, Number(line.on_hand)), line, units)}</span>
                <span role="cell" className="num buy">{short ? formatStock(line.short, line, units) : "✓"}{short && line.buy_cost !== null && <small className="muted">${Number(line.buy_cost).toFixed(2)}</small>}</span>
              </div>
            );
          })}
        </div>
      )}
      {missing.length > 0 && (
        <>
          <p className="small muted">{missing.length} to buy{total ? `, ${total}` : ""}{unpriced ? ` (${unpriced} without a price)` : ""}.</p>
          <div className="button-row">
            <Link className="tool-button primary-tool" href={`/stock/purchase?recipe=${versionId}`}>I bought these</Link>
            <button type="button" className="tool-button" onClick={copy}>{copied ? "Copied" : "Copy shopping list"}</button>
          </div>
        </>
      )}
    </section>
  );
}
