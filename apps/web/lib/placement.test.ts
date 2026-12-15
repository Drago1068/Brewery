import { describe, expect, it } from "vitest";

import { DONT_KNOW, byTopic, toSubmission, unanswered, type Quiz } from "./placement";

const quiz: Quiz = {
  quiz_version: "placement-v1",
  topics: { water: "Water chemistry", mash: "Mashing" },
  questions: [
    { id: "mash-2", topic: "mash", level: 2, prompt: "b", options: ["x", "y"] },
    { id: "water-1", topic: "water", level: 1, prompt: "a", options: ["x", "y"] },
    { id: "mash-1", topic: "mash", level: 1, prompt: "c", options: ["x", "y"] },
  ],
};

describe("placement quiz helpers", () => {
  it("sends I don't know as null", () => {
    expect(toSubmission({ "water-1": 1, "mash-1": DONT_KNOW })).toEqual({ "water-1": 1, "mash-1": null });
  });

  it("counts unanswered questions", () => {
    expect(unanswered(quiz, { "water-1": 0 })).toBe(2);
    expect(unanswered(quiz, { "water-1": 0, "mash-1": DONT_KNOW, "mash-2": 1 })).toBe(0);
  });

  it("groups by topic, easiest first", () => {
    const groups = byTopic(quiz);
    expect(groups.map(([title]) => title)).toEqual(["Water chemistry", "Mashing"]);
    expect(groups[1][1].map((q) => q.id)).toEqual(["mash-1", "mash-2"]);
  });
});
