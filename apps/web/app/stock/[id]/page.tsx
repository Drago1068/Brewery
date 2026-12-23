"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { ApiError, apiFetch } from "@/lib/api";
import { clientStorage, loadUnits } from "@/lib/settings";
import {
  CATEGORY_LABELS,
  formatPrice,
  formatSpec,
  formatStock,
  fromCanonical,
  historyLabel,
  historySign,
  inputUnit,
  specLabel,
  specToInput,
  specToStore,
  toCanonical,
  type IngredientDetail,
  type Lot,
} from "@/lib/stock";
import { InfoTip } from "@/app/components/info-tip";

function today() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function shortDate(value: string | null): string {
  if (!value) return "";
  return new Date(`${value.slice(0, 10)}T12:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

type LotForm = {
  amount: string;
  supplier: string;
  location: string;
  lot_code: string;
  purchase_date: string;
  cost: string;
  best_by_date: string;
  hop_alpha_acid_percent: string;
  yeast_manufactured_date: string;
  yeast_expiration_date: string;
  notes: string;
};

const emptyLot = (): LotForm => ({
  amount: "",
  supplier: "",
  location: "",
  lot_code: "",
  purchase_date: today(),
  cost: "",
  best_by_date: "",
  hop_alpha_acid_percent: "",
  yeast_manufactured_date: "",
  yeast_expiration_date: "",
  notes: "",
});

function lotToForm(lot: Lot): LotForm {
  return {
    amount: "",
    supplier: lot.supplier ?? "",
    location: lot.location ?? "",
    lot_code: lot.lot_code,
    purchase_date: lot.purchase_date ?? "",
    cost: lot.cost ?? "",
    best_by_date: lot.best_by_date ?? "",
    hop_alpha_acid_percent: lot.hop_alpha_acid_percent ?? "",
    yeast_manufactured_date: lot.yeast_manufactured_date ?? "",
    yeast_expiration_date: lot.yeast_expiration_date ?? "",
    notes: lot.notes ?? "",
  };
}

const orNull = (value: string) => value.trim() || null;

/** One ingredient, BeerSmith style: brand, description, specs, the lots you bought and what each one cost. */
export default function IngredientPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [item, setItem] = useState<IngredientDetail>();
  const [error, setError] = useState("");
  const [units] = useState(() => loadUnits(clientStorage()));
  const [panel, setPanel] = useState<"count" | "receive" | "specs" | string>();
  const [count, setCount] = useState("");
  const [alertAt, setAlertAt] = useState("");
  const [lotForm, setLotForm] = useState<LotForm>(emptyLot);
  const [brand, setBrand] = useState("");
  const [source, setSource] = useState("");
  const [place, setPlace] = useState("");
  const [notes, setNotes] = useState("");
  const [specs, setSpecs] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch<IngredientDetail>(`/stock/${id}`)
      .then(setItem)
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
        else setError(reason instanceof ApiError && reason.status === 404 ? "This ingredient is not in your library." : "Could not load this ingredient.");
      });
  }, [id, router]);

  if (!item) return <div className="page-shell compact-page">{error ? <div className="alert error" role="alert">{error}</div> : <p className="muted">Loading…</p>}</div>;
  const unit = inputUnit(item, units);
  const isHop = item.category === "HOP";
  const isYeast = item.category === "YEAST";

  function open(next: string) {
    if (!item) return;
    setFormError("");
    setPanel(next);
    if (next === "alert") setAlertAt(item.reorder_at ? fromCanonical(item.reorder_at, item, units) : "");
    if (next === "count") setCount(Number(item.on_hand) > 0 ? fromCanonical(item.on_hand, item, units) : "");
    if (next === "receive") setLotForm({ ...emptyLot(), supplier: item.source ?? "", location: item.usual_location ?? "", hop_alpha_acid_percent: isHop ? (item.specs?.alpha_acid_percent ?? "") : "" });
    if (next === "specs") {
      setBrand(item.manufacturer ?? "");
      setSource(item.usual_source ?? "");
      setPlace(item.usual_location ?? "");
      setNotes(item.notes ?? "");
      setSpecs(Object.fromEntries(item.spec_keys.map((key) => [key, specToInput(key, item.specs?.[key], units)])));
    }
    const lot = item.lots.find((entry) => entry.id === next);
    if (lot) setLotForm(lotToForm(lot));
  }

  async function run(action: () => Promise<IngredientDetail | void>) {
    setFormError("");
    setBusy(true);
    try {
      const next = await action();
      if (next) setItem(next);
      setPanel(undefined);
    } catch (cause) {
      setFormError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const saveCount = (event: FormEvent) => {
    event.preventDefault();
    run(async () => {
      const body = { mode: "count", amount: toCanonical(count, item, units) };
      await apiFetch(`/stock/${id}`, { method: "POST", body: JSON.stringify(body) });
      return apiFetch<IngredientDetail>(`/stock/${id}`);
    });
  };

  const lotBody = (form: LotForm) => ({
    supplier: orNull(form.supplier),
    location: orNull(form.location),
    purchase_date: orNull(form.purchase_date),
    cost: orNull(form.cost.replace("$", "")),
    best_by_date: orNull(form.best_by_date),
    hop_alpha_acid_percent: isHop ? orNull(form.hop_alpha_acid_percent) : null,
    yeast_manufactured_date: isYeast ? orNull(form.yeast_manufactured_date) : null,
    yeast_expiration_date: isYeast ? orNull(form.yeast_expiration_date) : null,
    notes: orNull(form.notes),
  });

  const receive = (event: FormEvent) => {
    event.preventDefault();
    run(() => apiFetch<IngredientDetail>(`/stock/${id}/lots`, {
      method: "POST",
      body: JSON.stringify({ ...lotBody(lotForm), amount: toCanonical(lotForm.amount, item, units), lot_code: orNull(lotForm.lot_code) }),
    }));
  };

  const saveLot = (event: FormEvent, lotId: string) => {
    event.preventDefault();
    run(() => apiFetch<IngredientDetail>(`/stock/lots/${lotId}`, { method: "PATCH", body: JSON.stringify(lotBody(lotForm)) }));
  };

  const saveAlert = (event: FormEvent, remove = false) => {
    event.preventDefault();
    const level = remove || !alertAt.trim() ? null : toCanonical(alertAt, item, units);
    run(() => apiFetch<IngredientDetail>(`/stock/${id}`, { method: "PATCH", body: JSON.stringify({ reorder_at: level }) }));
  };

  const saveSpecs = (event: FormEvent) => {
    event.preventDefault();
    const changed = Object.fromEntries(
      item.spec_keys
        .filter((key) => specs[key] !== specToInput(key, item.specs?.[key], units))
        .map((key) => [key, specToStore(key, specs[key], units)]),
    );
    run(() => apiFetch<IngredientDetail>(`/stock/${id}`, { method: "PATCH", body: JSON.stringify({ manufacturer: orNull(brand), source: orNull(source), location: orNull(place), notes: orNull(notes), specs: changed }) }));
  };

  const set = (key: keyof LotForm) => (event: { target: { value: string } }) => setLotForm((form) => ({ ...form, [key]: event.target.value }));

  const lotFields = (withAmount: boolean) => (
    <>
      <div className="lot-fields">
        {withAmount && (
          <label>Amount ({unit.label})<input autoFocus required inputMode="decimal" value={lotForm.amount} onChange={set("amount")} /></label>
        )}
        <label>Total price ($)<input inputMode="decimal" value={lotForm.cost} onChange={set("cost")} placeholder="e.g. 89.99" /></label>
        <label>Source<input list="supplier-list" value={lotForm.supplier} onChange={set("supplier")} placeholder="Shop or supplier" /></label>
        <label>Kept in<input list="place-list" value={lotForm.location} onChange={set("location")} placeholder="e.g. Freezer" /></label>
        <label>Bought<input type="date" value={lotForm.purchase_date} onChange={set("purchase_date")} /></label>
        {withAmount && <label>Lot code<input value={lotForm.lot_code} onChange={set("lot_code")} placeholder="From the bag (optional)" /></label>}
        {isHop && <label>Alpha acid % (this lot)<input inputMode="decimal" value={lotForm.hop_alpha_acid_percent} onChange={set("hop_alpha_acid_percent")} /></label>}
        {isYeast && <label>Made on<input type="date" value={lotForm.yeast_manufactured_date} onChange={set("yeast_manufactured_date")} /></label>}
        {isYeast && <label>Expires<input type="date" value={lotForm.yeast_expiration_date} onChange={set("yeast_expiration_date")} /></label>}
        {!isYeast && <label>Best by<input type="date" value={lotForm.best_by_date} onChange={set("best_by_date")} /></label>}
      </div>
      <label className="lot-notes">Quality notes<textarea rows={2} value={lotForm.notes} onChange={set("notes")} placeholder="Crush, freshness, smell, how it brewed" /></label>
    </>
  );

  const buttons = (label: string) => (
    <div className="button-row">
      <button className="tool-button primary-tool" disabled={busy}>{label}</button>
      <button type="button" className="tool-button" onClick={() => setPanel(undefined)}>Cancel</button>
      {formError && <p className="field-error" role="alert">{formError}</p>}
    </div>
  );

  const specRows = item.spec_keys.filter((key) => item.specs?.[key]);
  const openLots = item.lots.filter((lot) => Number(lot.remaining) > 0);
  const usedLots = item.lots.filter((lot) => Number(lot.remaining) <= 0);

  const lotRow = (lot: Lot) => {
    const each = lot.cost && Number(lot.received_quantity) > 0 ? String(Number(lot.cost) / Number(lot.received_quantity)) : null;
    const expiry = lot.yeast_expiration_date ?? lot.best_by_date;
    const expired = expiry ? expiry < today() : false;
    return (
      <li key={lot.id} className="lot-row">
        <div className="lot-head">
          <strong>{lot.lot_code}</strong>
          <span className="stock-amount">{formatStock(lot.remaining, item, units)} <span className="muted">of {formatStock(lot.received_quantity, item, units)}</span></span>
        </div>
        <div className="lot-meta muted">
          {[
            lot.supplier && `from ${lot.supplier}`,
            lot.location && `kept in ${lot.location}`,
            lot.purchase_date && `bought ${shortDate(lot.purchase_date)}`,
            lot.cost && `$${Number(lot.cost).toFixed(2)}${each ? ` (${formatPrice(each, item, units)})` : ""}`,
            lot.hop_alpha_acid_percent && `${Number(lot.hop_alpha_acid_percent)}% AA`,
            lot.yeast_manufactured_date && `made ${shortDate(lot.yeast_manufactured_date)}`,
          ].filter(Boolean).join(" · ")}
          {expiry && <span className={expired ? "lot-expired" : ""}>{` · ${isYeast ? "expires" : "best by"} ${shortDate(expiry)}${expired ? " (past)" : ""}`}</span>}
        </div>
        {lot.notes && <p className="lot-note">{lot.notes}</p>}
        {panel === lot.id ? (
          <form className="lot-form" onSubmit={(event) => saveLot(event, lot.id)}>
            {lotFields(false)}
            {buttons("Save lot")}
          </form>
        ) : (
          <button type="button" className="link-button" onClick={() => open(lot.id)}>Edit lot</button>
        )}
      </li>
    );
  };

  return (
    <div className="page-shell compact-page stock-page">
      <p className="crumb"><Link href="/stock">Inventory</Link> · {CATEGORY_LABELS[item.category] ?? item.category}</p>
      <div className="recipe-head">
        <div className="recipe-title">
          <h1>{item.name}</h1>
          <p className="muted">{[item.manufacturer, item.specs?.origin, item.specs?.type].filter(Boolean).join(" · ") || "No brand yet"}</p>
        </div>
      </div>

      <div className="vitals stock-vitals">
        <div><span>In stock</span><strong className={Number(item.on_hand) < 0 ? "low" : ""}>{formatStock(item.on_hand, item, units)}</strong></div>
        <div><span>Price</span><strong>{formatPrice(item.price_per_unit, item, units) || "—"}</strong></div>
        <div><span>Source</span><strong className="text-vital">{item.source ?? "—"}</strong></div>
        <div><span>Kept in</span><strong className="text-vital">{item.locations?.join(", ") || "—"}</strong></div>
        <div><span>Lots open</span><strong>{openLots.length}</strong></div>
        <div><span>Alert at<InfoTip topic="lowStock" label="low-stock alert" /></span><strong className={item.low ? "low" : ""}>{item.reorder_at ? formatStock(item.reorder_at, item, units) : "—"}</strong></div>
      </div>

      <div className="button-row stock-actions">
        <button type="button" className="tool-button primary-tool" onClick={() => open("receive")}>Add purchase</button>
        <button type="button" className="tool-button" onClick={() => open("count")}>Count</button>
        <button type="button" className="tool-button" onClick={() => open("specs")}>Edit details</button>
        <button type="button" className="tool-button" onClick={() => open("alert")}>Low-stock alert</button>
      </div>
      {item.low && <p className="field-error" role="status">Low: {formatStock(item.on_hand, item, units)} left, alert at {formatStock(item.reorder_at ?? "0", item, units)}.</p>}

      {panel === "alert" && (
        <form className="card stock-form" onSubmit={saveAlert}>
          <label className="stock-input">
            <input autoFocus inputMode="decimal" value={alertAt} onChange={(event) => setAlertAt(event.target.value)} aria-label={`Warn at ${unit.label}`} />
            <span>{unit.label}: warn when stock is at or below this</span>
          </label>
          <div className="button-row">
            <button className="tool-button primary-tool" disabled={busy}>Save alert</button>
            {item.reorder_at && <button type="button" className="tool-button" disabled={busy} onClick={(event) => saveAlert(event, true)}>Remove alert</button>}
            <button type="button" className="tool-button" onClick={() => setPanel(undefined)}>Cancel</button>
            {formError && <p className="field-error" role="alert">{formError}</p>}
          </div>
        </form>
      )}

      {panel === "count" && (
        <form className="card stock-form" onSubmit={saveCount}>
          <label className="stock-input">
            <input autoFocus inputMode="decimal" value={count} onChange={(event) => setCount(event.target.value)} aria-label={`Amount on hand in ${unit.label}`} />
            <span>{unit.label} on hand</span>
          </label>
          <p className="muted small">A lower count comes out of the oldest lots first.</p>
          {buttons("Save count")}
        </form>
      )}

      {panel === "receive" && (
        <form className="card lot-form" onSubmit={receive} aria-label="Add purchase">
          <h2 className="compact-title">Add purchase <InfoTip topic="receiveLot" label="add purchase" /></h2>
          {lotFields(true)}
          {buttons("Add to stock")}
        </form>
      )}

      {panel === "specs" ? (
        <form className="card lot-form" onSubmit={saveSpecs} aria-label="Edit details">
          <div className="lot-fields">
            <label>Brand<input value={brand} onChange={(event) => setBrand(event.target.value)} /></label>
            <label>Usual source<input list="supplier-list" value={source} onChange={(event) => setSource(event.target.value)} placeholder={item.source ?? "Shop or supplier"} /></label>
            <label>Usually kept in<input list="place-list" value={place} onChange={(event) => setPlace(event.target.value)} placeholder="e.g. Freezer" /></label>
            {item.spec_keys.map((key) => (
              <label key={key}>
                {specLabel(key)}{key.endsWith("_temperature_c") ? (units === "us" ? " (°F)" : " (°C)") : ""}
                <input value={specs[key] ?? ""} onChange={(event) => setSpecs((current) => ({ ...current, [key]: event.target.value }))} />
              </label>
            ))}
          </div>
          <label className="lot-notes">Description<textarea rows={4} value={notes} onChange={(event) => setNotes(event.target.value)} /></label>
          {buttons("Save details")}
        </form>
      ) : (
        <section className="card stock-details" aria-label="Details">
          {item.notes && <p className="stock-notes">{item.notes}</p>}
          {specRows.length > 0 ? (
            <dl className="spec-list">
              {specRows.map((key) => (
                <div key={key}><dt>{specLabel(key)}</dt><dd>{formatSpec(key, item.specs?.[key], units)}</dd></div>
              ))}
            </dl>
          ) : (
            !item.notes && <p className="muted">No description or specs yet. Tap Edit details, or import your BeerSmith ingredient library.</p>
          )}
        </section>
      )}

      <datalist id="supplier-list">{item.suppliers?.map((name) => <option key={name} value={name} />)}</datalist>
      <datalist id="place-list">{item.all_locations?.map((name) => <option key={name} value={name} />)}</datalist>

      <section aria-labelledby="lots-heading">
        <h2 id="lots-heading" className="compact-title">Lots <InfoTip topic="lots" label="lots" /></h2>
        {item.lots.length === 0 ? (
          <p className="muted">No lots yet. Tap Add purchase when you buy some.</p>
        ) : (
          <ul className="recipe-table lot-list">{openLots.map(lotRow)}</ul>
        )}
        {usedLots.length > 0 && (
          <details className="used-lots">
            <summary>Used up ({usedLots.length})</summary>
            <ul className="recipe-table lot-list">{usedLots.map(lotRow)}</ul>
          </details>
        )}
      </section>

      {item.history.length > 0 && (
        <section aria-labelledby="history-heading">
          <h2 id="history-heading" className="compact-title">History <InfoTip topic="stockHistory" label="stock history" /></h2>
          <ul className="recipe-table history-list">
            {item.history.map((entry, index) => {
              const change = historySign(entry);
              return (
                <li key={index}>
                  <span className="muted">{shortDate(entry.at)}</span>
                  <span>
                    {historyLabel(entry.kind)}
                    {entry.batch_id ? <> for <Link href={`/batches/${entry.batch_id}`}>{entry.batch ?? "batch"}</Link></> : null}
                    {entry.lot_code ? <span className="muted"> · {entry.lot_code}</span> : null}
                  </span>
                  <span className={change < 0 ? "num low" : "num"}>{change < 0 ? "−" : "+"}{formatStock(Math.abs(change), item, units)}</span>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
