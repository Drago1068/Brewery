import { describe, expect, it } from "vitest";

import { askedFor, ideaFromSearch, ideaLink, ideaNotes, ideaProcess } from "./ideas";

describe("recipe ideas", () => {
  it("says what was asked for", () => {
    expect(askedFor({ wish: "dry and hoppy", max_buy: 2 })).toBe("“dry and hoppy” · buy up to 2 things");
    expect(askedFor({ wish: null, max_buy: 0 })).toBe("buy nothing");
    expect(askedFor({ wish: null, max_buy: 1 })).toBe("buy up to 1 thing");
    expect(askedFor({ wish: null, max_buy: null })).toBe("buy whatever it needs");
  });

  it("links to the editor and reads the link back", () => {
    const link = ideaLink("abc", 1);
    expect(link).toBe("/recipes/new?ideas=abc&idea=2");
    expect(ideaFromSearch(link.split("?")[1])).toEqual({ ideas_id: "abc", idea_number: 2 });
    for (const search of ["", "?ideas=abc", "?ideas=abc&idea=0", "?idea=1", "?ideas=abc&idea=x"]) expect(ideaFromSearch(search)).toBeNull();
  });

  it("fills in the mash and fermentation and keeps the reasons as notes", () => {
    const process = ideaProcess({ mash: { temperature_c: "66.67", minutes: 60 }, fermentation: { temperature_c: "19.44", days: 10 } });
    expect(process.mash.steps).toEqual([{ name: "Saccharification", temperature_c: "66.67", minutes: 60 }]);
    expect(process.fermentation.steps[0]).toMatchObject({ days: "10", temperature_c: "19.44" });
    expect(ideaNotes({ pitch: "Citrus.", why: "Old Cascade.", watch_for: "Aroma" })).toBe("Citrus.\n\nOld Cascade.\n\nWatch for: Aroma");
  });
});
