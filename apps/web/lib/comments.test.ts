import { expect, it } from "vitest";

import { byPage, openCount, type Comment } from "./comments";

const comment = (id: string, page: string, done = false): Comment => ({
  id, page, done, created_at: "2026-12-30T00:00:00Z", author: "Pat", page_title: `Title ${id}`, body: "x", can_delete: true,
});

it("groups comments by screen, newest screen first, under its latest heading", () => {
  const groups = byPage([comment("3", "/a"), comment("2", "/b"), comment("1", "/a")]);
  expect(groups.map((g) => [g.page, g.title, g.comments.length])).toEqual([["/a", "Title 3", 2], ["/b", "Title 2", 1]]);
});

it("counts only comments still open", () => {
  expect(openCount([comment("1", "/"), comment("2", "/", true)])).toBe(1);
});
