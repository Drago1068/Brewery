"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { RecipeStars } from "@/app/components/recipe-stars";
import { SrmSwatch } from "@/app/components/srm-swatch";
import { ApiError, apiFetch } from "@/lib/api";
import { formatVolume } from "@/lib/recipe";
import { clientStorage, loadUnits } from "@/lib/settings";
import { buyCost, formatStock, type Brewable } from "@/lib/stock";

import { RecipeIdeas } from "./ideas";

const PAGE = 40;

/** The brewer's own recipes ranked by how little there is to buy. */
export default function FromStockPage() {
  const router = useRouter();
  const [recipes, setRecipes] = useState<Brewable[]>();
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [atMost, setAtMost] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const [units] = useState(() => loadUnits(clientStorage()));

  useEffect(() => {
    apiFetch<Brewable[]>("/stock/brewable").then(setRecipes).catch((reason) => {
      if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
      else setError("Could not compare your recipes with your inventory.");
    });
  }, [router]);

  if (!recipes) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Comparing recipes with your inventory…</p>}</div>;
  const needle = query.trim().toLowerCase();
  const shown = recipes
    .filter((recipe) => atMost === "" || recipe.to_buy.length <= Number(atMost))
    .filter((recipe) => !needle || `${recipe.name} ${recipe.style_name ?? ""}`.toLowerCase().includes(needle));
  const ready = recipes.filter((recipe) => recipe.to_buy.length === 0).length;

  return (
    <div className="page-shell compact-page">
      <p className="crumb"><Link href="/">Recipes</Link> · <Link href="/stock">Inventory</Link></p>
      <div className="list-head"><h1>What can I brew? <InfoTip topic="brewable" label="what can I brew" /> <span className="muted">{ready} ready now</span></h1></div>
      <RecipeIdeas units={units} />
      <div className="list-filters">
        <input type="search" aria-label="Search recipes" placeholder="Search name or style" value={query} onChange={(event) => setQuery(event.target.value)} />
        <select aria-label="How much to buy" value={atMost} onChange={(event) => setAtMost(event.target.value)}>
          <option value="">Any number to buy</option>
          <option value="0">Nothing to buy</option>
          <option value="1">1 or less to buy</option>
          <option value="3">3 or less to buy</option>
        </select>
      </div>
      <div className="batch-list" role="list" aria-label="Recipes by what is on hand">
        {shown.length === 0 && <div className="empty-row">{recipes.length ? "No recipe matches." : "No recipes with ingredients yet."}</div>}
        {shown.slice(0, limit).map((recipe) => {
          const missing = recipe.to_buy.length;
          const cost = buyCost(Number(recipe.buy_cost), recipe.unpriced, missing);
          return (
            <Link className="batch-card" role="listitem" key={recipe.version_id} href={`/recipes/${recipe.version_id}`}>
              <div className="batch-card-head">
                <strong>{recipe.name}</strong>
                {recipe.rating ? <RecipeStars rating={recipe.rating} /> : null}
              </div>
              <div className="batch-facts">
                {recipe.style_name && <span>{recipe.style_name}</span>}
                <span>{formatVolume(recipe.batch_size_liters, units)}</span>
                {recipe.color_srm && <span className="srm-cell"><SrmSwatch srm={recipe.color_srm} size={14} />{Number(recipe.color_srm).toFixed(0)} SRM</span>}
                {recipe.abv_percent && <span>{Number(recipe.abv_percent).toFixed(1)}%</span>}
              </div>
              {missing === 0
                ? <p className="buy-line ok">You have all {recipe.ingredients} ingredients</p>
                : <p className="buy-line"><strong>Buy {missing} of {recipe.ingredients}{cost ? `, ${cost}` : ""}:</strong> {recipe.to_buy.slice(0, 4).map((line) => `${formatStock(line.short, line, units)} ${line.name}`).join(", ")}{missing > 4 ? ` and ${missing - 4} more` : ""}</p>}
            </Link>
          );
        })}
      </div>
      {shown.length > limit && <button type="button" className="tool-button" onClick={() => setLimit(limit + PAGE)}>Show more ({shown.length - limit} left)</button>}
    </div>
  );
}
