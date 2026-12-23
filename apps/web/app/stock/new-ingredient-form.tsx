"use client";

import { FormEvent, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { UnitSystem } from "@/lib/settings";
import { NEW_TYPES, SPEC_CHOICES, defaultUnit, inputUnit, specLabel, specToStore, toCanonical, type IngredientDetail, type NewType, type StockOptions, type StockRow } from "@/lib/stock";

const UNIT_SUFFIX: Record<string, string> = { color_lovibond: "°L", potential_ppg: "ppg", diastatic_power_lintner: "°Lintner" };
const HINTS: Record<string, string> = {
  color_lovibond: "e.g. 2.4", potential_ppg: "e.g. 37", yield_percent: "e.g. 80", alpha_acid_percent: "e.g. 12.5",
  product_id: "e.g. US-05 or WLP001", origin: "e.g. Germany", strength_percent: "e.g. 88 for lactic acid",
};

function suffix(key: string, units: UnitSystem): string {
  if (key.endsWith("_temperature_c")) return units === "us" ? "°F" : "°C";
  if (key.endsWith("_percent")) return "%";
  return UNIT_SUFFIX[key] ?? "";
}

/** Add an ingredient to the library. The fields follow its type; "On hand now" puts it in stock as well. */
export function NewIngredientForm({ options, units, name = "", withStock = true, onCreated, onCancel }: {
  options: StockOptions;
  units: UnitSystem;
  name?: string;
  withStock?: boolean;
  onCreated: (item: IngredientDetail) => void;
  onCancel: () => void;
}) {
  const [type, setType] = useState<NewType>("FERMENTABLE");
  const [unit, setUnit] = useState<StockRow["unit"]>("g");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const keys = options.spec_keys[type] ?? [];
  const free = type === "MISCELLANEOUS" || type === "WATER_ADDITION";
  const row = { category: type, unit };
  const isHop = type === "HOP";
  const isYeast = type === "YEAST";

  function choose(next: NewType) {
    setType(next);
    setUnit(defaultUnit(next));
    setError("");
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (key: string) => String(form.get(key) ?? "").trim() || null;
    setError("");
    try {
      const specs: Record<string, string> = {};
      for (const key of keys) {
        const value = specToStore(key, text(`spec-${key}`) ?? "", units);
        if (value) specs[key] = value;
      }
      if (type === "FERMENTABLE" && !specs.potential_ppg && !specs.yield_percent) throw new Error("Enter the potential (ppg) or the yield %. Recipes need one of them.");
      const amount = text("amount");
      if (!amount && text("cost")) throw new Error("Enter the amount you have, or leave the price empty.");
      const lot = amount ? {
        amount: toCanonical(amount, row, units),
        cost: text("cost")?.replace("$", "") ?? null,
        purchase_date: text("purchase_date"),
        lot_code: text("lot_code"),
        best_by_date: text("best_by_date"),
        yeast_manufactured_date: text("yeast_manufactured_date"),
        yeast_expiration_date: text("yeast_expiration_date"),
        hop_alpha_acid_percent: isHop ? specs.alpha_acid_percent ?? null : null,
      } : null;
      setBusy(true);
      onCreated(await apiFetch<IngredientDetail>("/stock/ingredients", {
        method: "POST",
        body: JSON.stringify({ name: text("name"), category: type, unit, manufacturer: text("brand"), source: text("source"), location: text("location"), notes: text("notes"), specs, lot }),
      }));
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  return (
    <form className="card lot-form" onSubmit={save} aria-label="Add ingredient">
      <div className="picker-tabs" role="tablist" aria-label="Ingredient type">
        {NEW_TYPES.map((item) => (
          <button key={item.key} type="button" role="tab" aria-selected={type === item.key} className="picker-tab" onClick={() => choose(item.key)}>{item.label}</button>
        ))}
      </div>
      <div className="lot-fields">
        <label className="wide">Name<input name="name" required maxLength={180} defaultValue={name} /></label>
        <label>Brand<input name="brand" maxLength={180} placeholder={isYeast ? "Lab, e.g. Fermentis" : "Maker"} /></label>
        <label>Source<input name="source" list="new-sources" maxLength={180} placeholder="Shop or supplier" /></label>
        <label>Kept in<input name="location" list="new-places" maxLength={160} placeholder="e.g. Freezer" /></label>
        {free && (
          <label>Measured
            <select value={unit} onChange={(event) => setUnit(event.target.value as StockRow["unit"])}>
              <option value="g">By weight ({units === "us" ? "oz" : "g"})</option>
              <option value="L">As a liquid ({units === "us" ? "fl oz" : "L"})</option>
              <option value="each">By the piece</option>
            </select>
          </label>
        )}
      </div>
      <datalist id="new-sources">{options.suppliers.map((item) => <option key={item} value={item} />)}</datalist>
      <datalist id="new-places">{options.locations.map((item) => <option key={item} value={item} />)}</datalist>

      {/* Keyed by type so values typed for one type never carry over to another. */}
      <fieldset className="plain-fieldset" key={type}>
        <legend>Details</legend>
        <div className="lot-fields">
          {keys.map((key) => {
            const choices = SPEC_CHOICES[type]?.[key];
            const mark = suffix(key, units);
            const required = key === "alpha_acid_percent";
            return (
              <label key={key}>
                {specLabel(key)}{mark ? ` (${mark})` : ""}
                <input name={`spec-${key}`} required={required} inputMode={mark ? "decimal" : undefined} list={choices ? `choices-${key}` : undefined} placeholder={HINTS[key]} />
                {choices && <datalist id={`choices-${key}`}>{choices.map((item) => <option key={item} value={item} />)}</datalist>}
              </label>
            );
          })}
        </div>
        {type === "FERMENTABLE" && <p className="muted small">Potential or yield is enough; the other is worked out.</p>}
      </fieldset>
      <label className="lot-notes">Description<textarea name="notes" rows={2} maxLength={4000} /></label>

      {withStock && (
        <fieldset className="plain-fieldset" key={`stock-${type}`}>
          <legend>On hand now (optional)</legend>
          <div className="lot-fields">
            <label>Amount ({inputUnit(row, units).label})<input name="amount" inputMode="decimal" /></label>
            <label>Total price ($)<input name="cost" inputMode="decimal" /></label>
            <label>Bought<input name="purchase_date" type="date" /></label>
            <label>Lot code<input name="lot_code" maxLength={160} placeholder="From the bag" /></label>
            {isYeast ? (
              <>
                <label>Made on<input name="yeast_manufactured_date" type="date" /></label>
                <label>Expires<input name="yeast_expiration_date" type="date" /></label>
              </>
            ) : <label>Best by<input name="best_by_date" type="date" /></label>}
          </div>
        </fieldset>
      )}
      {error && <p className="field-error" role="alert">{error}</p>}
      <div className="button-row">
        <button className="tool-button primary-tool" disabled={busy}>{busy ? "Saving…" : "Add ingredient"}</button>
        <button type="button" className="tool-button" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}
