"use client";

import { FormEvent, useMemo, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { Ingredient } from "@/lib/designer";
import { PICKER_TABS, ingredientSpec, searchIngredients } from "@/lib/recipeDesign";

const UNIT: Record<string, Ingredient["canonical_unit"]> = { FERMENTABLE: "g", HOP: "g", YEAST: "each", MISCELLANEOUS: "g", WATER_ADDITION: "g" };

/** BeerSmith's "Add Grain / Hops / Yeast / Misc" dialog as one inline search panel. */
export function IngredientPicker({ catalog, onPick, onCreated }: { catalog: Ingredient[]; onPick: (item: Ingredient) => void; onCreated: (item: Ingredient) => void }) {
  const [tab, setTab] = useState<string>("FERMENTABLE");
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const results = useMemo(() => searchIngredients(catalog, query, tab), [catalog, query, tab]);
  const count = useMemo(() => catalog.filter((item) => item.category === tab).length, [catalog, tab]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const attributes: Record<string, string> = {};
    if (tab === "FERMENTABLE") { attributes.potential_ppg = text("ppg"); attributes.color_lovibond = text("color") || "0"; }
    if (tab === "HOP") { attributes.alpha_acid_percent = text("alpha"); attributes.form = text("form") || "pellet"; }
    if (tab === "YEAST" && text("attenuation")) { attributes.min_attenuation_percent = text("attenuation"); attributes.max_attenuation_percent = text("attenuation"); }
    setError("");
    try {
      const created = await apiFetch<Ingredient>("/ingredients", {
        method: "POST",
        body: JSON.stringify({ name: text("name"), category: tab, manufacturer: text("maker") || null, canonical_unit: UNIT[tab], attributes }),
      });
      onCreated(created);
      setCreating(false);
      setQuery("");
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  return (
    <div className="picker" role="group" aria-label="Add ingredient">
      <div className="picker-tabs" role="tablist">
        {PICKER_TABS.map((item) => (
          <button key={item.key} type="button" role="tab" aria-selected={tab === item.key} className="picker-tab" onClick={() => { setTab(item.key); setCreating(false); }}>
            {item.label}
          </button>
        ))}
      </div>
      <div className="picker-search">
        <input aria-label="Search ingredients" type="search" placeholder={`Search ${count} ${PICKER_TABS.find((t) => t.key === tab)?.label.toLowerCase()}…`} value={query} onChange={(e) => setQuery(e.target.value)} />
        <button type="button" className="tool-button" onClick={() => setCreating(!creating)}>{creating ? "Close" : "New"}</button>
      </div>
      {creating ? (
        <form className="picker-new" onSubmit={create}>
          <label>Name<input name="name" required maxLength={180} defaultValue={query} /></label>
          <label>Maker<input name="maker" maxLength={180} /></label>
          {tab === "FERMENTABLE" && <><label>PPG<input name="ppg" required inputMode="decimal" placeholder="36" /></label><label>Color °L<input name="color" inputMode="decimal" placeholder="2" /></label></>}
          {tab === "HOP" && <><label>AA %<input name="alpha" required inputMode="decimal" placeholder="12" /></label><label>Form<select name="form" defaultValue="pellet"><option value="pellet">Pellet</option><option value="leaf">Leaf</option><option value="cryo">Cryo</option></select></label></>}
          {tab === "YEAST" && <label>Attenuation %<input name="attenuation" inputMode="decimal" placeholder="77" /></label>}
          <button className="primary">Add to library</button>
          {error && <p className="field-error" role="alert">{error}</p>}
        </form>
      ) : (
        <ul className="picker-results" aria-label="Matching ingredients">
          {results.map((item) => (
            <li key={item.id}>
              <button type="button" onClick={() => onPick(item)}>
                <strong>{item.name}</strong>
                <span className="muted">{[item.manufacturer, ingredientSpec(item)].filter(Boolean).join(" · ")}</span>
                <span className="picker-add" aria-hidden>+</span>
              </button>
            </li>
          ))}
          {results.length === 0 && <li className="muted small picker-empty">No match. Press New to add it to your library.</li>}
        </ul>
      )}
    </div>
  );
}
