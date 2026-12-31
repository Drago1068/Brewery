import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { LESSON_FOR, anyOf, findLessons, forgetOpenTests, hasProgress, inline, openTestKey, parseBody, progressOf, type AcademyModule } from "./academy";

const lesson = (id: string, title: string, status: "new" | "done" | "updated" = "new") =>
  ({ id, module_id: "m", title, minutes: 5, level: 1, audience: "all", own: false, status });
const modules: AcademyModule[] = [
  { id: "water", title: "Water", summary: "Ions and pH", audience: "all", test: null, skills: 1, skills_shown: 1, lessons: [lesson("a", "Six ions", "done"), lesson("b", "Mash pH", "updated")] },
  { id: "hops", title: "Hops", summary: "Acids and oils", audience: "all", test: { correct: 9, out_of: 10, percent: 90, passed: true, taken_at: "" }, skills: 2, skills_shown: 0, lessons: [lesson("c", "Dry hopping")] },
];

describe("academy", () => {
  it("counts lessons learned, modules passed and skills shown", () => {
    expect(progressOf(modules)).toEqual({ done: 2, lessons: 3, passed: 1, modules: 2, skillsShown: 1, skills: 3 });
  });

  it("names who can sign off", () => {
    expect([[], ["Ivan"], ["Ivan", "Noah"], ["Ivan", "Noah", "Sam"]].map(anyOf)).toEqual(["", "Ivan", "Ivan or Noah", "Ivan, Noah or Sam"]);
  });

  it("offers a reset only when there is something to clear", () => {
    const fresh = { modules: [{ ...modules[1], test: null }], exam: null, placement: null, review_due: 0 };
    expect(hasProgress(fresh)).toBe(false);
    expect(hasProgress({ ...fresh, modules })).toBe(true);
    expect(hasProgress({ ...fresh, placement: { level: "Foundations", taken_at: "" } })).toBe(true);
  });

  it("forgets half-finished tests and nothing else", () => {
    sessionStorage.setItem(openTestKey("module", "hops"), "{}");
    sessionStorage.setItem("csrf_token", "x");
    forgetOpenTests(sessionStorage);
    expect(Object.keys(sessionStorage)).toEqual(["csrf_token"]);
  });

  it("finds lessons by title, or a whole module by its name", () => {
    expect(findLessons(modules, "dry").flatMap((m) => m.lessons.map((l) => l.id))).toEqual(["c"]);
    expect(findLessons(modules, "WATER")[0].lessons).toHaveLength(2);
    expect(findLessons(modules, "")).toBe(modules);
    expect(findLessons(modules, "nothing")).toEqual([]);
  });

  it("reads paragraphs, lists and tables", () => {
    expect(parseBody("One\nline.\n\n- a\n- b\n\n1. x\n2. y\n\n| Ion | ppm |\n| --- | --- |\n| Ca | 50 |\n\nEnd.")).toEqual([
      { kind: "p", text: "One line." },
      { kind: "ul", items: ["a", "b"] },
      { kind: "ol", items: ["x", "y"] },
      { kind: "table", head: ["Ion", "ppm"], rows: [["Ca", "50"]] },
      { kind: "p", text: "End." },
    ]);
  });

  it("reads headings and formulas, each on its own line", () => {
    expect(parseBody("Text.\n### The chemistry\nMore\ntext:\n~ A + B → C\nAfter.")).toEqual([
      { kind: "p", text: "Text." },
      { kind: "heading", text: "The chemistry" },
      { kind: "p", text: "More text:" },
      { kind: "formula", text: "A + B → C" },
      { kind: "p", text: "After." },
    ]);
  });

  it("marks bold and italic and leaves other stars alone", () => {
    expect(inline("**Calcium** is *key*, 2 * 3 * 4")).toEqual([
      { text: "Calcium", style: "bold" }, { text: " is " }, { text: "key", style: "italic" }, { text: ", 2 * 3 * 4" },
    ]);
  });

  it("points every (i) button at a lesson that exists", () => {
    const folder = join(__dirname, "../../api/brewing_api/data/academy");
    const ids = readdirSync(folder).flatMap((file) => [...readFileSync(join(folder, file), "utf8").matchAll(/^## (\S+)/gm)].map((match) => match[1]));
    expect(ids.length).toBeGreaterThan(40);
    expect(Object.values(LESSON_FOR).filter((id) => !ids.includes(id))).toEqual([]);
  });
});
