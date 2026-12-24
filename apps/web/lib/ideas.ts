import type { DesignLine } from "./recipe";
import type { Brewable, NeedLine } from "./stock";

/** A recipe of the brewer's own that the AI would brew now. */
export type RecipePick = { recipe_id: string; why: string; swaps: string[]; recipe: Brewable };

/** A new recipe from the inventory. Lines, volumes and temperatures are in stored units;
 * the numbers are the app's own calculation and stock is as it stands now. */
export type NewIdea = {
  name: string;
  style_name: string | null;
  pitch: string;
  why: string;
  watch_for: string;
  lines: DesignLine[];
  equipment_profile_id: string;
  batch_size_liters: string;
  boil_minutes: number;
  attenuation: string;
  mash: { temperature_c: string; minutes: number };
  fermentation: { temperature_c: string; days: number };
  numbers: { og: string; fg: string; abv_percent: string; ibu: string; color_srm: string };
  /** Numbers outside the style, and anything the answer got wrong. */
  checks: string[];
  stock: NeedLine[];
  saved_version_id: string | null;
};

export type IdeasRun = {
  id: string;
  created_at: string;
  model: string;
  wish: string | null;
  max_buy: number | null;
  my_recipes: RecipePick[];
  new_recipes: NewIdea[];
};
export type Ideas = { enabled: boolean; runs: IdeasRun[] };

export const BUY_CHOICES = [
  { value: "0", label: "Buy nothing" },
  { value: "2", label: "Buy up to 2 things" },
  { value: "4", label: "Buy up to 4 things" },
  { value: "", label: "Buy whatever it needs" },
] as const;

/** "hoppy and dry · buy up to 2 things", what this answer was asked for. */
export function askedFor(run: Pick<IdeasRun, "wish" | "max_buy">): string {
  const buy = run.max_buy === null ? "buy whatever it needs" : run.max_buy === 0 ? "buy nothing" : `buy up to ${run.max_buy} thing${run.max_buy === 1 ? "" : "s"}`;
  return run.wish ? `“${run.wish}” · ${buy}` : buy;
}

/** Where the editor opens a new idea; ideas are numbered from 1. */
export function ideaLink(runId: string, index: number): string {
  return `/recipes/new?ideas=${runId}&idea=${index + 1}`;
}

export type IdeaSource = { ideas_id: string; idea_number: number };

/** The idea named in the editor's address, if any. */
export function ideaFromSearch(search: string): IdeaSource | null {
  const params = new URLSearchParams(search);
  const id = params.get("ideas");
  const number = Number(params.get("idea"));
  return id && Number.isInteger(number) && number >= 1 ? { ideas_id: id, idea_number: number } : null;
}

/** The recipe notes kept with a saved idea. */
export function ideaNotes(idea: Pick<NewIdea, "pitch" | "why" | "watch_for">): string {
  return [idea.pitch, idea.why, `Watch for: ${idea.watch_for}`].join("\n\n").slice(0, 4000);
}

/** The process tabs an idea fills in; the rest starts empty, as in a new recipe. */
export function ideaProcess(idea: Pick<NewIdea, "mash" | "fermentation">) {
  return {
    mash: { ph: "5.40", steps: [{ name: "Saccharification", temperature_c: idea.mash.temperature_c, minutes: idea.mash.minutes }] },
    fermentation: { profile: null, steps: [{ name: "Primary", days: String(idea.fermentation.days), temperature_c: idea.fermentation.temperature_c, end_temperature_c: null }] },
    carbonation: null, yeast_starter: null, water: null, target_carbonation_volumes: null,
  };
}
