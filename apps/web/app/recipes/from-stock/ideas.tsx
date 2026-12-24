"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { InfoTip } from "@/app/components/info-tip";
import { RecipeStars } from "@/app/components/recipe-stars";
import { SrmSwatch } from "@/app/components/srm-swatch";
import { ApiError, apiFetch } from "@/lib/api";
import { formatGravity, loadGravityUnit, type GravityUnit } from "@/lib/gravity";
import { BUY_CHOICES, askedFor, ideaLink, type Ideas, type IdeasRun, type NewIdea } from "@/lib/ideas";
import { formatVolume } from "@/lib/recipe";
import { clientStorage, type UnitSystem } from "@/lib/settings";
import { buyCost, formatStock, needSummary, type NeedLine } from "@/lib/stock";

type Equipment = { id: string; name: string; is_default: boolean; default_batch_liters: string };

function BuyLine({ lines, units }: { lines: NeedLine[]; units: UnitSystem }) {
  const { missing, cost, unpriced } = needSummary(lines);
  if (!missing.length) return <p className="buy-line ok">You have everything for it</p>;
  const price = buyCost(cost, unpriced, missing.length);
  return <p className="buy-line"><strong>Buy {missing.length}{price ? `, ${price}` : ""}:</strong> {missing.map((line) => `${formatStock(line.short, line, units)} ${line.name}`).join(", ")}</p>;
}

function NewIdeaCard({ idea, href, units, gravity }: { idea: NewIdea; href: string; units: UnitSystem; gravity: GravityUnit }) {
  const n = idea.numbers;
  return (
    <article className="batch-card idea-card">
      <div className="batch-card-head"><strong>{idea.name}</strong>{idea.style_name && <small>{idea.style_name}</small>}</div>
      <p className="idea-text">{idea.pitch}</p>
      <div className="batch-facts">
        <span>OG {formatGravity(n.og, gravity)}</span>
        <span>{Number(n.abv_percent).toFixed(1)}%</span>
        <span>{Number(n.ibu).toFixed(0)} IBU</span>
        <span className="srm-cell"><SrmSwatch srm={n.color_srm} size={14} />{Number(n.color_srm).toFixed(0)} SRM</span>
      </div>
      <p className="idea-text muted">{idea.why}</p>
      <BuyLine lines={idea.stock} units={units} />
      {idea.checks.length > 0 && <ul className="idea-checks">{idea.checks.map((check) => <li key={check}>{check}</li>)}</ul>}
      <details>
        <summary>Ingredients and watch-outs</summary>
        <ul className="idea-lines">{idea.stock.map((line) => <li key={line.ingredient_id}>{formatStock(line.needed, line, units)} {line.name}</li>)}</ul>
        <p className="idea-text"><strong>Watch for:</strong> {idea.watch_for}</p>
      </details>
      <div>
        {idea.saved_version_id
          ? <Link className="tool-button" href={`/recipes/${idea.saved_version_id}`}>Open saved recipe</Link>
          : <Link className="tool-button" href={href}>Open in recipe editor</Link>}
      </div>
    </article>
  );
}

function Run({ run, units, gravity }: { run: IdeasRun; units: UnitSystem; gravity: GravityUnit }) {
  return (
    <>
      {run.my_recipes.length > 0 && <>
        <h3>From your recipes</h3>
        <div className="batch-list">
          {run.my_recipes.map((pick) => (
            <article className="batch-card idea-card" key={pick.recipe_id}>
              <div className="batch-card-head"><strong><Link href={`/recipes/${pick.recipe.version_id}`}>{pick.recipe.name}</Link></strong>{pick.recipe.rating ? <RecipeStars rating={pick.recipe.rating} /> : null}</div>
              <p className="idea-text">{pick.why}</p>
              <BuyLine lines={pick.recipe.to_buy} units={units} />
              {pick.swaps.length > 0 && <p className="buy-line"><strong>Or swap in:</strong> {pick.swaps.join("; ")}</p>}
            </article>
          ))}
        </div>
      </>}
      {run.new_recipes.length > 0 && <>
        <h3>New recipes</h3>
        <div className="batch-list">
          {run.new_recipes.map((idea, index) => <NewIdeaCard key={index} idea={idea} href={ideaLink(run.id, index)} units={units} gravity={gravity} />)}
        </div>
      </>}
      <p className="muted small">Asked {new Date(run.created_at).toLocaleString()}: {askedFor(run)} · {run.model}</p>
    </>
  );
}

/** What the AI would brew from the inventory. Nothing is saved as a recipe until an idea
 * is opened in the editor and saved there. */
export function RecipeIdeas({ units }: { units: UnitSystem }) {
  const [ideas, setIdeas] = useState<Ideas>();
  const [wish, setWish] = useState("");
  const [maxBuy, setMaxBuy] = useState("2");
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [equipmentId, setEquipmentId] = useState("");
  const [shown, setShown] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [gravity] = useState(() => loadGravityUnit(clientStorage()));

  useEffect(() => {
    apiFetch<Ideas>("/recipe-ideas").then(setIdeas).catch(() => setError("Could not load earlier ideas."));
    apiFetch<Equipment[]>("/equipment-profiles").then((profiles) => {
      setEquipment(profiles);
      setEquipmentId((profiles.find((profile) => profile.is_default) ?? profiles[0])?.id ?? "");
    }).catch(() => undefined);
  }, []);

  async function ask(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const run = await apiFetch<IdeasRun>("/recipe-ideas", { method: "POST", body: JSON.stringify({ wish: wish.trim() || null, max_buy: maxBuy === "" ? null : Number(maxBuy), equipment_profile_id: equipmentId || null }) });
      setIdeas((current) => ({ enabled: true, runs: [run, ...(current?.runs ?? [])] }));
      setShown(0);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "The ideas could not be made.");
    } finally {
      setBusy(false);
    }
  }

  const runs = ideas?.runs ?? [];
  const run = runs[shown];
  return (
    <section className="card ideas" aria-labelledby="ideas-heading">
      <h2 id="ideas-heading">Ask for ideas <InfoTip topic="recipeIdeas" label="AI recipe ideas" /></h2>
      {ideas && !ideas.enabled && (
        <p className="muted small">AI is off. To turn it on, create a key at platform.claude.com (paid separately from a Claude subscription), then paste it when the NAS update asks for the Anthropic API key.</p>
      )}
      {ideas?.enabled && (
        <form className="list-filters" onSubmit={ask}>
          <input aria-label="What you feel like brewing" placeholder="Optional: dry and hoppy, under 6%" maxLength={300} value={wish} onChange={(event) => setWish(event.target.value)} />
          <select aria-label="How much to buy for an idea" value={maxBuy} onChange={(event) => setMaxBuy(event.target.value)}>
            {BUY_CHOICES.map((choice) => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
          </select>
          {equipment.length > 1 && (
            <select aria-label="Equipment and batch size" value={equipmentId} onChange={(event) => setEquipmentId(event.target.value)}>
              {equipment.map((item) => <option key={item.id} value={item.id}>{item.name}, {formatVolume(item.default_batch_liters, units)}</option>)}
            </select>
          )}
          <button className="primary" disabled={busy}>{busy ? "Thinking… (a minute or two)" : "Suggest beers"}</button>
        </form>
      )}
      {error && <p className="field-error" role="alert">{error}</p>}
      {run && <div className="ai-review" aria-live="polite"><Run run={run} units={units} gravity={gravity} /></div>}
      {runs.length > 1 && (
        <div className="button-row">
          <button type="button" className="tool-button" disabled={shown >= runs.length - 1} onClick={() => setShown(shown + 1)}>Earlier ideas</button>
          <button type="button" className="tool-button" disabled={shown === 0} onClick={() => setShown(shown - 1)}>Newer ideas</button>
        </div>
      )}
    </section>
  );
}
