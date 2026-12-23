"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import { ApiError, apiFetch } from "@/lib/api";
import { clientStorage, loadUnits } from "@/lib/settings";
import type { StockOptions } from "@/lib/stock";

import { NewIngredientForm } from "../new-ingredient-form";

export default function NewIngredientPage() {
  const router = useRouter();
  const [options, setOptions] = useState<StockOptions>();
  const [error, setError] = useState("");
  const [units] = useState(() => loadUnits(clientStorage()));

  useEffect(() => {
    apiFetch<StockOptions>("/stock/options").then(setOptions).catch((reason) => {
      if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
      else setError("Could not load the form.");
    });
  }, [router]);

  return (
    <div className="page-shell compact-page stock-page">
      <p className="crumb"><Link href="/stock">Inventory</Link></p>
      <div className="list-head"><h1>Add ingredient <InfoTip topic="newIngredient" label="add ingredient" /></h1></div>
      {error && <div className="alert error" role="alert">{error}</div>}
      {options && <NewIngredientForm options={options} units={units} onCreated={(item) => router.push(`/stock/${item.ingredient_id}`)} onCancel={() => router.push("/stock")} />}
    </div>
  );
}
