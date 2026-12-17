"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { formatVolume } from "@/lib/recipe";
import { clientStorage, loadUnits } from "@/lib/settings";
import type { FermentationSessionSummary } from "@/lib/fermentation";

type Recipe = {
  id: string;
  name: string;
  version_id: string;
  version_number: number;
  target_mash_temperature: string | null;
  target_mash_ph: string | null;
  target_mash_gravity: string | null;
  planned_mash_duration_minutes: number;
  style_name: string | null;
  batch_size_liters: string | null;
  og: string | null;
  abv_percent: string | null;
  ibu: string | null;
  color_srm: string | null;
  version_count: number;
  updated_at: string | null;
  folder: string | null;
};

function fixed(value: string | null, places: number) {
  const number = Number(value);
  return value === null || !Number.isFinite(number) ? "–" : number.toFixed(places);
}

export default function Dashboard() {
  const router = useRouter();
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [activeId, setActiveId] = useState<string>();
  const [activeFermentationId, setActiveFermentationId] = useState<string>();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [folder, setFolder] = useState("");
  const [units] = useState(() => loadUnits(clientStorage()));
  const [sort, setSort] = useState<"recent" | "name">("recent");

  useEffect(() => {
    Promise.all([
      apiFetch<Recipe[]>("/recipes"),
      apiFetch<{ id: string } | null>("/brew-sessions/active"),
      apiFetch<FermentationSessionSummary[]>("/fermentation-sessions"),
    ])
      .then(([items, active, fermentations]) => {
        setRecipes(items);
        setActiveId(active?.id);
        const open = fermentations.find(
          (item) => item.status !== "CLOSED" && item.status !== "ABORTED",
        );
        setActiveFermentationId(open?.id);
      })
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError("Could not load the brewing workspace.");
      })
      .finally(() => setLoading(false));
  }, [router]);

  async function createRecipe(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    const payload = Object.fromEntries(form.entries());
    try {
      const recipe = await apiFetch<Recipe>("/recipes", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setRecipes((current) => [recipe, ...current]);
      event.currentTarget.reset();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Recipe could not be created.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <div className="loading" aria-live="polite">Loading your brewery…</div>;

  const folders = [...new Set(recipes.map((recipe) => recipe.folder).filter(Boolean))].sort() as string[];
  const needle = query.trim().toLowerCase();
  const shown = recipes
    .filter((recipe) => !folder || recipe.folder === folder)
    .filter((recipe) => !needle || `${recipe.name} ${recipe.style_name ?? ""}`.toLowerCase().includes(needle))
    .sort((a, b) => (sort === "name" ? a.name.localeCompare(b.name) : (b.updated_at ?? "").localeCompare(a.updated_at ?? "")));

  return (
    <div className="page-shell compact-page">
      {error && <div className="alert error" role="alert">{error}</div>}
      {activeId && (
        <section id="active-brew" className="active-banner">
          <div><span className="pulse" /> Active brew session ready to resume</div>
          <button className="secondary" onClick={() => router.push(`/brew/${activeId}`)}>Resume brew</button>
        </section>
      )}
      {activeFermentationId && (
        <section id="active-fermentation" className="active-banner">
          <div><span className="pulse" /> Fermentation worksheet ready to resume</div>
          <button className="secondary" onClick={() => router.push(`/ferment/${activeFermentationId}`)}>
            Resume fermentation
          </button>
        </section>
      )}

      <div className="list-head">
        <h1>Recipes <span className="muted">{shown.length === recipes.length ? recipes.length : `${shown.length} of ${recipes.length}`}</span></h1>
        <Link className="tool-button primary-tool" href="/designer">New recipe</Link>
      </div>
      <div className="list-filters">
        <input type="search" aria-label="Search recipes" placeholder="Search name or style" value={query} onChange={(event) => setQuery(event.target.value)} />
        {folders.length > 0 && (
          <select aria-label="Folder" value={folder} onChange={(event) => setFolder(event.target.value)}>
            <option value="">All folders</option>
            {folders.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
        )}
        <select aria-label="Sort" value={sort} onChange={(event) => setSort(event.target.value as "recent" | "name")}>
          <option value="recent">Newest first</option>
          <option value="name">Name A–Z</option>
        </select>
      </div>

      <div className="recipe-table" role="table" aria-label="Recipes">
        <div className="recipe-row recipe-row-head" role="row">
          <span>Name</span><span>Style</span><span>Size</span><span>OG</span><span>IBU</span><span>SRM</span><span>ABV</span>
        </div>
        {shown.length === 0 && <div className="empty-row">{recipes.length ? "No recipe matches." : "No recipes yet. Use New recipe, or import from BeerSmith."}</div>}
        {shown.map((recipe) => (
          <Link className="recipe-row" role="row" key={recipe.id} href={`/recipes/${recipe.version_id}`}>
            <strong className="name">{recipe.name} <small>v{recipe.version_number}</small></strong>
            <span className="style">{recipe.style_name ?? ""}</span>
            <span className="num">{formatVolume(recipe.batch_size_liters, units)}</span>
            <span className="num">{recipe.og ? Number(recipe.og).toFixed(3) : "–"}</span>
            <span className="num">{fixed(recipe.ibu, 0)}<em> IBU</em></span>
            <span className="num">{fixed(recipe.color_srm, 1)}<em> SRM</em></span>
            <span className="num">{recipe.abv_percent ? `${Number(recipe.abv_percent).toFixed(1)}%` : "–"}</span>
          </Link>
        ))}
      </div>

      <details className="card quick-create">
        <summary>Quick recipe (mash targets only)</summary>
        <form className="form-stack compact" onSubmit={createRecipe}>
          <label>Recipe name<input name="name" required maxLength={160} placeholder="House Pale Ale" /></label>
          <div className="field-pair">
            <label>Mash target (°F)<input name="target_mash_temperature" type="number" defaultValue="152" min="100" max="180" step="0.01" required /></label>
            <label>Duration (min)<input name="planned_mash_duration_minutes" type="number" defaultValue="60" min="1" max="240" required /></label>
          </div>
          <div className="field-pair">
            <label>Target pH<input name="target_mash_ph" type="number" defaultValue="5.30" min="0" max="14" step="0.01" required /></label>
            <label>pH tolerance<input name="mash_ph_tolerance" type="number" defaultValue="0.05" min="0" max="2" step="0.01" required /></label>
          </div>
          <div className="field-pair">
            <label>Target gravity<input name="target_mash_gravity" type="number" defaultValue="1.050" min="1" max="1.2" step="0.001" required /></label>
            <label>SG tolerance<input name="mash_gravity_tolerance" type="number" defaultValue="0.003" min="0" max="0.1" step="0.001" required /></label>
          </div>
          <button className="primary" disabled={busy}>{busy ? "Saving…" : "Create recipe v1"}</button>
        </form>
      </details>
    </div>
  );
}
